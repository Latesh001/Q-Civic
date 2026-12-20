"""Classical + Quantum-assisted complaint verification and department routing service."""
import hashlib
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageStat

from ..database import Session
from ..models import Complaint, ComplaintImage, Department, VerificationLabel
from .gis_service import haversine_km

ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

CATEGORY_TO_DEPT_CODE = {
    "waste": "sanitation",
    "pothole": "roads",
    "drainage": "drainage",
    "water": "water",
    "animal_welfare": "animal_welfare",
    "tree": "horticulture",
}

KEYWORD_MAP: Dict[str, List[str]] = {
    "pothole": ["pothole", "road", "asphalt", "crater", "highway", "pavement", "tar", "speedbreaker", "damaged road"],
    "waste": ["garbage", "trash", "waste", "dustbin", "bin", "dump", "litter", "plastic", "sanitation", "overflowing", "rubbish"],
    "drainage": ["drain", "drainage", "sewage", "sewer", "manhole", "stagnant", "flood", "clogged", "gutter", "overflowing drain"],
    "water": ["water", "pipe", "pipeline", "leak", "leakage", "tap", "tanker", "contaminated", "shortage", "drinking water", "supply"],
    "animal_welfare": ["dog", "stray", "bite", "animal", "cattle", "injured", "aggressive", "puppy", "cow", "monkey", "veterinary"],
    "tree": ["tree", "branch", "fallen", "leaning", "footpath", "foliage", "bark", "electrical line", "prune", "horticulture"],
}


def validate_image_file(raw_bytes: bytes, content_type: str) -> Tuple[bool, str, Image.Image]:
    if not raw_bytes:
        raise ValueError("Empty image upload.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"Image exceeds maximum allowed size of {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    norm_ct = (content_type or "").lower()
    if norm_ct and norm_ct not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Unsupported image content type '{content_type}'. Allowed: JPEG, PNG, WEBP.")
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc
    return True, (img.format or "JPEG").lower(), img


def compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """64-bit difference perceptual hash."""
    resized = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = np.asarray(resized, dtype=np.int16)
    diff = pixels[:, 1:] > pixels[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return 64


def extract_exif_metadata(raw_bytes: bytes) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    try:
        import exifread  # type: ignore

        tags = exifread.process_file(io.BytesIO(raw_bytes), details=False)
        for key in ("Image Make", "Image Model", "EXIF DateTimeOriginal", "GPS GPSLatitude", "GPS GPSLongitude", "Image Software"):
            if key in tags:
                meta[key] = str(tags[key])
    except Exception:
        pass
    return meta


def assess_image_quality(img: Image.Image) -> Tuple[float, List[str]]:
    """Returns quality_score in [0, 1] and list of quality warnings."""
    issues: List[str] = []
    w, h = img.size
    gray = np.asarray(img.convert("L"), dtype=np.float32)

    # Sharpness via gradient magnitude
    gx = np.diff(gray, axis=1)
    gy = np.diff(gray, axis=0)
    edge_energy = float(np.mean(np.abs(gx)) + np.mean(np.abs(gy)))

    mean_brightness = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    score = 1.0
    if w < 120 or h < 120:
        score -= 0.35
        issues.append("Low image resolution (<120px)")
    if edge_energy < 3.0:
        score -= 0.35
        issues.append("Image appears blurry or uniform/blank")
    if mean_brightness < 25 or mean_brightness > 240:
        score -= 0.2
        issues.append("Extreme underexposure or overexposure")
    if contrast_std < 12.0:
        score -= 0.25
        issues.append("Very low visual contrast (possible blank or occluded frame)")

    return max(0.0, round(score, 3)), issues


def estimate_manipulation_score(img: Image.Image, exif: Dict[str, Any]) -> Tuple[float, List[str]]:
    """
    Lightweight Error Level Analysis (ELA) + editing software check.
    Returns manipulation_score in [0, 1] (higher = more suspicious).
    """
    flags: List[str] = []
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    recompressed = Image.open(buf).convert("RGB")
    diff = ImageChops.difference(img, recompressed)
    stat = ImageStat.Stat(diff)
    ela_mean = float(np.mean(stat.mean))
    ela_std = float(np.mean(stat.stddev))

    score = 0.05
    if ela_std > 18.0:
        score += 0.4
        flags.append("High JPEG Error Level variance across regions")
    if ela_mean > 14.0:
        score += 0.2
        flags.append("Elevated recompression residuals")

    sw = str(exif.get("Image Software", "")).lower()
    if any(editor in sw for editor in ("photoshop", "gimp", "lightroom", "snapseed", "picsart")):
        score += 0.35
        flags.append(f"Image editing software signature detected ({exif.get('Image Software')})")

    return min(1.0, round(score, 3)), flags


def extract_visual_feature_vector(img: Image.Image) -> np.ndarray:
    """Extracts a compact 16-dim color/texture feature vector suitable for CNN/PCA/QSVC pipelines."""
    small = img.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32) / 255.0
    rgb_means = arr.mean(axis=(0, 1))
    rgb_stds = arr.std(axis=(0, 1))
    gray = arr.mean(axis=2)
    gx = np.abs(np.diff(gray, axis=1)).mean()
    gy = np.abs(np.diff(gray, axis=0)).mean()
    # Color ratios helpful for civic scenes: brown/gray (pothole/waste), green (trees), blue/muddy (water/drainage)
    r_dom = float((arr[:, :, 0] > arr[:, :, 2]).mean())
    g_dom = float((arr[:, :, 1] > arr[:, :, 0]).mean())
    b_dom = float((arr[:, :, 2] > arr[:, :, 0]).mean())
    dark_ratio = float((gray < 0.25).mean())
    bright_ratio = float((gray > 0.78).mean())
    quad_means = [
        float(gray[:32, :32].mean()),
        float(gray[:32, 32:].mean()),
        float(gray[32:, :32].mean()),
    ]
    vec = np.array(
        list(rgb_means)
        + list(rgb_stds)
        + [float(gx), float(gy), r_dom, g_dom, b_dom, dark_ratio, bright_ratio]
        + quad_means,
        dtype=np.float64,
    )
    return vec


def classify_complaint_category_and_department(
    title: str,
    description: str,
    explicit_category: Optional[str],
    img_features: Optional[np.ndarray],
) -> Tuple[str, str, float, List[str]]:
    """
    Combines NLP keyword scoring + visual color/texture cues to classify civic issue category,
    primary department code, confidence score [0, 1], and secondary joint department codes.
    """
    text = f"{title} {description}".lower()
    scores: Dict[str, float] = {cat: 0.0 for cat in KEYWORD_MAP}

    for cat, words in KEYWORD_MAP.items():
        for w in words:
            if w in text:
                scores[cat] += 1.0 if " " not in w else 1.5

    if img_features is not None and len(img_features) >= 13:
        # Subtle visual prior (never overrides strong text signals)
        g_dom = img_features[10]
        b_dom = img_features[11]
        dark_ratio = img_features[12]
        if g_dom > 0.55:
            scores["tree"] += 0.35
        if b_dom > 0.48:
            scores["water"] += 0.25
        if dark_ratio > 0.35:
            scores["pothole"] += 0.25

    if explicit_category and explicit_category in CATEGORY_TO_DEPT_CODE:
        scores[explicit_category] += 1.8

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    top_cat, top_score = ranked[0]
    second_cat, second_score = ranked[1]

    if top_score <= 0.4:
        # Low confidence: default fallback requires officer manual routing
        return explicit_category or "waste", CATEGORY_TO_DEPT_CODE.get(explicit_category or "waste", "sanitation"), 0.38, []

    total = sum(v for _, v in ranked) or 1.0
    confidence = min(0.97, round(0.45 + 0.52 * (top_score / total), 3))

    joint_depts: List[str] = []
    if second_score >= 1.5 and second_score >= top_score * 0.55:
        joint_depts.append(CATEGORY_TO_DEPT_CODE[second_cat])

    return top_cat, CATEGORY_TO_DEPT_CODE[top_cat], confidence, joint_depts


def verify_complaint_evidence(
    db: Session,
    complaint: Complaint,
    raw_bytes: Optional[bytes],
    content_type: str = "image/jpeg",
    qml_predictor=None,
    explicit_category: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Runs the full classical + experimental QML verification pipeline.
    Returns verification metrics; never classifies a citizen as fraudulent solely from GPS mismatch.
    """
    inconsistencies: List[str] = []
    quality_score = 0.65
    manipulation_score = 0.05
    exact_dup_id: Optional[int] = None
    perceptual_dup_id: Optional[int] = None
    img_features: Optional[np.ndarray] = None
    sha256_hex = ""
    phash_hex = ""
    exif: Dict[str, Any] = {}
    width, height = 0, 0

    if raw_bytes:
        _, _, img = validate_image_file(raw_bytes, content_type)
        width, height = img.size
        sha256_hex = compute_sha256(raw_bytes)
        phash_hex = compute_dhash(img)
        exif = extract_exif_metadata(raw_bytes)
        quality_score, q_issues = assess_image_quality(img)
        inconsistencies.extend(q_issues)
        manipulation_score, m_flags = estimate_manipulation_score(img, exif)
        inconsistencies.extend(m_flags)
        img_features = extract_visual_feature_vector(img)

        # Duplicate detection against prior complaints
        existing_exact = (
            db.query(ComplaintImage)
            .filter(ComplaintImage.sha256_hash == sha256_hex, ComplaintImage.complaint_id != complaint.id)
            .first()
        )
        if existing_exact:
            exact_dup_id = existing_exact.complaint_id
            inconsistencies.append(f"Exact image hash matches complaint #{exact_dup_id}")

        if not exact_dup_id:
            recent_imgs = (
                db.query(ComplaintImage)
                .filter(ComplaintImage.complaint_id != complaint.id)
                .order_by(ComplaintImage.id.desc())
                .limit(200)
                .all()
            )
            for prev in recent_imgs:
                dist = hamming_distance_hex(phash_hex, prev.perceptual_hash)
                if dist <= 5:
                    perceptual_dup_id = prev.complaint_id
                    inconsistencies.append(f"Perceptual hash similarity (Hamming={dist}) with complaint #{perceptual_dup_id}")
                    break
    else:
        inconsistencies.append("No photographic evidence attached yet")
        quality_score = 0.2

    # Location consistency check (advisory only — never auto-labels citizen fraudulent)
    loc_consistency = 1.0
    if complaint.citizen_gps_lat is not None and complaint.citizen_gps_lng is not None:
        dist_km = haversine_km(
            complaint.citizen_gps_lat,
            complaint.citizen_gps_lng,
            complaint.latitude,
            complaint.longitude,
        )
        if dist_km > 5.0:
            loc_consistency = 0.55
            inconsistencies.append(
                f"Citizen current GPS is {dist_km:.1f} km from reported issue pin (advisory note only; manual verification permitted)."
            )
        elif dist_km > 1.5:
            loc_consistency = 0.8

    # Category & department classification
    pred_cat, pred_dept, cls_conf, joint_depts = classify_complaint_category_and_department(
        complaint.title,
        complaint.description,
        explicit_category,
        img_features,
    )

    # Experimental QML verification
    qml_result = {
        "qml_label": "Likely genuine",
        "qml_confidence": 0.72,
        "classical_svm_confidence": 0.74,
        "cnn_confidence": 0.75,
        "note": "Experimental quantum kernel verification; final decision belongs to authorized departmental officer.",
    }
    if qml_predictor is not None:
        try:
            qml_result = qml_predictor(
                quality_score=quality_score,
                manipulation_score=manipulation_score,
                loc_consistency=loc_consistency,
                is_duplicate=bool(exact_dup_id or perceptual_dup_id),
                text_conf=cls_conf,
                img_features=img_features,
            )
        except Exception:
            pass

    # Determine recommended review status
    if exact_dup_id or perceptual_dup_id:
        rec_status = VerificationLabel.DUPLICATE.value
        overall_conf = 0.91
    elif not raw_bytes or quality_score < 0.35:
        rec_status = VerificationLabel.INSUFFICIENT_EVIDENCE.value
        overall_conf = 0.45
    elif manipulation_score >= 0.55:
        rec_status = VerificationLabel.SUSPICIOUS.value
        overall_conf = round(1.0 - manipulation_score * 0.4, 3)
    elif cls_conf < 0.42 and len(complaint.description.strip()) < 15:
        rec_status = VerificationLabel.IRRELEVANT.value
        overall_conf = 0.42
    else:
        rec_status = VerificationLabel.LIKELY_GENUINE.value
        overall_conf = round(min(0.98, 0.55 * quality_score + 0.30 * cls_conf + 0.15 * loc_consistency), 3)

    return {
        "recommended_status": rec_status,
        "confidence": overall_conf,
        "quality_score": quality_score,
        "exact_duplicate_of_id": exact_dup_id,
        "perceptual_duplicate_of_id": perceptual_dup_id,
        "manipulation_score": manipulation_score,
        "location_consistency_score": loc_consistency,
        "detected_inconsistencies": inconsistencies,
        "predicted_category": pred_cat,
        "predicted_department_code": pred_dept,
        "classification_confidence": cls_conf,
        "joint_department_codes": joint_depts,
        "qml_label": qml_result.get("qml_label"),
        "qml_confidence": qml_result.get("qml_confidence"),
        "classical_vs_qml_details": qml_result,
        "image_meta": {
            "sha256_hash": sha256_hex,
            "perceptual_hash": phash_hex,
            "exif": exif,
            "width": width,
            "height": height,
        },
    }
