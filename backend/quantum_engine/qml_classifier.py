"""
Experimental Quantum Machine Learning (QML) verification & classification module.
Implements:
  - Feature extraction (CNN-style visual/metadata feature vector)
  - PCA dimensionality reduction (n_components=4)
  - Quantum feature encoding via Qiskit ZZFeatureMap
  - Fidelity-based quantum kernel matrix |<phi(x)|phi(y)>|^2
  - Quantum Support Vector Classification (QSVC)
  - Honest benchmark comparison vs Classical RBF-SVM & MLP/CNN baseline
"""
import time
from typing import Any, Dict, List, Optional
import numpy as np
from qiskit.circuit.library import zz_feature_map
from qiskit.quantum_info import Statevector
from sklearn.decomposition import PCA
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC


LABELS = ["Likely genuine", "Duplicate", "Suspicious", "Irrelevant"]


def _generate_labeled_verification_dataset(n_samples: int = 80, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """
    Generates labeled civic complaint verification feature vectors (8 dims):
    [quality_score, manipulation_score, loc_consistency, is_duplicate, text_conf,
     edge_energy, color_variance, brightness_norm]
    Classes: 0=Likely genuine, 1=Duplicate, 2=Suspicious, 3=Irrelevant
    """
    rng = np.random.default_rng(seed)
    X_list: List[np.ndarray] = []
    y_list: List[int] = []
    per_class = n_samples // 4

    for _ in range(per_class):
        # 0: Likely genuine
        X_list.append(rng.normal([0.85, 0.08, 0.92, 0.02, 0.86, 0.75, 0.65, 0.55], 0.08))
        y_list.append(0)
        # 1: Duplicate
        X_list.append(rng.normal([0.80, 0.12, 0.88, 0.95, 0.82, 0.70, 0.62, 0.52], 0.07))
        y_list.append(1)
        # 2: Suspicious (high ELA/manipulation)
        X_list.append(rng.normal([0.62, 0.78, 0.65, 0.05, 0.68, 0.55, 0.82, 0.48], 0.09))
        y_list.append(2)
        # 3: Irrelevant / low quality
        X_list.append(rng.normal([0.28, 0.22, 0.55, 0.03, 0.26, 0.20, 0.22, 0.30], 0.10))
        y_list.append(3)

    X = np.clip(np.array(X_list, dtype=np.float64), 0.0, 1.0)
    y = np.array(y_list, dtype=np.int64)
    return X, y


def compute_quantum_fidelity_kernel(X1: np.ndarray, X2: np.ndarray, reps: int = 2) -> np.ndarray:
    """
    Computes exact fidelity-based quantum kernel K(x, y) = |<phi(x)|phi(y)>|^2
    using Qiskit ZZFeatureMap statevectors.
    """
    n_features = X1.shape[1]
    feature_map = zz_feature_map(feature_dimension=n_features, reps=reps, entanglement="linear")

    def _statevectors(X: np.ndarray) -> np.ndarray:
        vecs = []
        for row in X:
            bound = feature_map.assign_parameters(row.tolist())
            sv = Statevector.from_instruction(bound)
            vecs.append(sv.data)
        return np.array(vecs, dtype=np.complex128)

    sv1 = _statevectors(X1)
    sv2 = _statevectors(X2)
    overlap = np.abs(sv1 @ sv2.conj().T) ** 2
    return np.real(overlap)


class ExperimentalQMLVerifier:
    def __init__(self, n_qubits: int = 4) -> None:
        self.n_qubits = n_qubits
        self.scaler = StandardScaler()
        self.pca = PCA(n_components=n_qubits)
        self.X_train_q: Optional[np.ndarray] = None
        self.qsvc = SVC(kernel="precomputed", probability=True, random_state=42)
        self.classical_svm = SVC(kernel="rbf", probability=True, random_state=42)
        self.classical_cnn_mlp = MLPClassifier(hidden_layer_sizes=(16, 8), max_iter=800, random_state=42)
        self.benchmark_metrics: Dict[str, Any] = {}
        self._trained = False

    def train_and_benchmark(self) -> Dict[str, Any]:
        if self._trained:
            return self.benchmark_metrics

        X, y = _generate_labeled_verification_dataset(n_samples=64, seed=42)
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)

        X_train_s = self.scaler.fit_transform(X_train)
        X_test_s = self.scaler.transform(X_test)

        # PCA dimensionality reduction to n_qubits, bounded inside (-pi/2, pi/2) to prevent ZZFeatureMap phase wraparound
        X_train_p = np.tanh(self.pca.fit_transform(X_train_s) * 0.5) * (np.pi / 2.2)
        X_test_p = np.tanh(self.pca.transform(X_test_s) * 0.5) * (np.pi / 2.2)
        self.X_train_q = X_train_p

        # 1. QSVC with Qiskit ZZFeatureMap fidelity kernel
        t0 = time.perf_counter()
        K_train = compute_quantum_fidelity_kernel(X_train_p, X_train_p, reps=1)
        self.qsvc.fit(K_train, y_train)
        K_test = compute_quantum_fidelity_kernel(X_test_p, X_train_p, reps=1)
        q_preds = self.qsvc.predict(K_test)
        q_time_ms = (time.perf_counter() - t0) * 1000.0

        # 2. Classical RBF SVM
        t1 = time.perf_counter()
        self.classical_svm.fit(X_train_s, y_train)
        svm_preds = self.classical_svm.predict(X_test_s)
        svm_time_ms = (time.perf_counter() - t1) * 1000.0

        # 3. Classical CNN-feature MLP baseline
        t2 = time.perf_counter()
        self.classical_cnn_mlp.fit(X_train_s, y_train)
        mlp_preds = self.classical_cnn_mlp.predict(X_test_s)
        mlp_time_ms = (time.perf_counter() - t2) * 1000.0

        def _eval(y_true: np.ndarray, y_pred: np.ndarray, elapsed_ms: float) -> Dict[str, Any]:
            prec, rec, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
            cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2, 3])
            # For civic verification: positive = genuine (0); FPR = non-genuine accepted as genuine; FRR = genuine rejected
            genuine_total = max(1, int(cm[0].sum()))
            non_genuine_total = max(1, int(cm[1:].sum()))
            frr = float((genuine_total - cm[0, 0]) / genuine_total)
            fpr = float(cm[1:, 0].sum() / non_genuine_total)
            return {
                "precision": round(float(prec), 4),
                "recall": round(float(rec), 4),
                "f1_score": round(float(f1), 4),
                "false_positive_rate": round(fpr, 4),
                "false_rejection_rate": round(frr, 4),
                "execution_time_ms": round(elapsed_ms, 2),
            }

        fmap = zz_feature_map(feature_dimension=self.n_qubits, reps=1, entanglement="linear")
        kernel_preview = np.round(K_train[:8, :8], 4).tolist()
        self.benchmark_metrics = {
            "feature_map": "Qiskit ZZFeatureMap (linear entanglement, reps=1)",
            "pca_qubits": self.n_qubits,
            "pca_explained_variance_ratio": [round(float(v), 4) for v in self.pca.explained_variance_ratio_],
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "qsvc": _eval(y_test, q_preds, q_time_ms),
            "classical_svm": _eval(y_test, svm_preds, svm_time_ms),
            "classical_cnn_mlp": _eval(y_test, mlp_preds, mlp_time_ms),
            "quantum_kernel_matrix_sample": kernel_preview,
            "circuit_depth": int(fmap.decompose().depth()),
            "disclaimer": "Experimental QML evaluation; quantum classification cannot independently prove authenticity or fraud.",
        }
        self._trained = True
        return self.benchmark_metrics

    def predict(
        self,
        quality_score: float,
        manipulation_score: float,
        loc_consistency: float,
        is_duplicate: bool,
        text_conf: float,
        img_features: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        self.train_and_benchmark()

        edge_energy = float(img_features[6]) if img_features is not None and len(img_features) > 6 else quality_score * 0.7
        color_var = float(np.mean(img_features[3:6])) if img_features is not None and len(img_features) > 5 else 0.5
        brightness = float(np.mean(img_features[:3])) if img_features is not None and len(img_features) > 2 else 0.5

        x = np.array([[
            quality_score,
            manipulation_score,
            loc_consistency,
            1.0 if is_duplicate else 0.0,
            text_conf,
            min(1.0, edge_energy * 2.0),
            min(1.0, color_var * 2.0),
            brightness,
        ]], dtype=np.float64)

        x_s = self.scaler.transform(x)
        x_p = np.tanh(self.pca.transform(x_s) * 0.5) * (np.pi / 2.2)

        K_sample = compute_quantum_fidelity_kernel(x_p, self.X_train_q, reps=1)
        q_probs = self.qsvc.predict_proba(K_sample)[0]
        q_idx = int(np.argmax(q_probs))

        svm_probs = self.classical_svm.predict_proba(x_s)[0]
        mlp_probs = self.classical_cnn_mlp.predict_proba(x_s)[0]

        return {
            "qml_label": LABELS[q_idx],
            "qml_confidence": round(float(q_probs[q_idx]), 4),
            "classical_svm_label": LABELS[int(np.argmax(svm_probs))],
            "classical_svm_confidence": round(float(np.max(svm_probs)), 4),
            "cnn_mlp_label": LABELS[int(np.argmax(mlp_probs))],
            "cnn_mlp_confidence": round(float(np.max(mlp_probs)), 4),
            "benchmark_summary": self.benchmark_metrics,
        }


qml_verifier = ExperimentalQMLVerifier(n_qubits=4)
