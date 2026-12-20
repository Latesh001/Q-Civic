import React, { useEffect, useState } from "react";
import { Atom, Cpu, FlaskConical, Play, TriangleAlert } from "lucide-react";
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Layout } from "../components/Layout";
import { apiRequest } from "../services/api";
import { QuantumJob } from "../types";

export const QuantumResearchDashboard: React.FC = () => {
  const [jobs, setJobs] = useState<QuantumJob[]>([]);
  const [selected, setSelected] = useState<QuantumJob | null>(null);
  const [problemType, setProblemType] = useState<string>("qml_classification");
  const [deptCode, setDeptCode] = useState<string>("roads");
  const [simulateFailure, setSimulateFailure] = useState(false);
  const [running, setRunning] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Interactive Live QML Evidence Verifier
  const [qmlInput, setQmlInput] = useState({
    quality_score: 0.88,
    manipulation_score: 0.06,
    location_consistency: 0.95,
    is_duplicate: false,
    text_confidence: 0.86,
  });
  const [qmlSampleRes, setQmlSampleRes] = useState<any>(null);

  const loadJobs = async () => {
    try {
      const list = await apiRequest<QuantumJob[]>("/quantum/jobs?limit=25");
      setJobs(list);
      if (list.length > 0 && !selected) {
        setSelected(list[0]);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadJobs();
  }, []);

  const runExperiment = async () => {
    setRunning(true);
    setErrMsg(null);
    try {
      const res = await apiRequest<QuantumJob>("/quantum/optimize", {
        method: "POST",
        body: JSON.stringify({
          problem_type: problemType,
          department_code: deptCode || null,
          shots: 512,
          simulate_failure: simulateFailure,
        }),
      });
      setSelected(res);
      await loadJobs();
    } catch (e: any) {
      setErrMsg(e.message);
    } finally {
      setRunning(false);
    }
  };

  const runLiveQmlSample = async () => {
    try {
      const res = await apiRequest("/quantum/qml-verify-sample", {
        method: "POST",
        body: JSON.stringify(qmlInput),
      });
      setQmlSampleRes(res);
    } catch (e: any) {
      setErrMsg(e.message);
    }
  };

  const renderQuboHeatmap = (matrix: number[][]) => {
    if (!matrix || matrix.length === 0) return null;
    const sub = matrix.slice(0, 8).map((r) => r.slice(0, 8));
    const maxAbs = Math.max(1, ...sub.flat().map((v) => Math.abs(v)));
    return (
      <div className="inline-grid gap-1" style={{ gridTemplateColumns: `repeat(${sub.length}, minmax(28px, 1fr))` }}>
        {sub.flatMap((row, i) =>
          row.map((val, j) => {
            const norm = Math.min(1, Math.abs(val) / maxAbs);
            const bg =
              val === 0
                ? "rgba(148,163,184,0.15)"
                : val > 0
                ? `rgba(239,68,68,${0.18 + norm * 0.72})`
                : `rgba(16,185,129,${0.18 + norm * 0.72})`;
            return (
              <div
                key={`${i}-${j}`}
                title={`Q[${i},${j}] = ${val}`}
                style={{ backgroundColor: bg }}
                className="h-7 px-1 rounded text-[9px] font-mono flex items-center justify-center border border-slate-200/40 dark:border-slate-700/40"
              >
                {Math.round(val)}
              </div>
            );
          })
        )}
      </div>
    );
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Atom className="w-6 h-6 text-indigo-600" /> Quantum Research & Benchmarking Lab
          </h1>
          <p className="text-sm text-slate-500">
            Execute live Qiskit Aer QAOA, Quantum Knapsack, Weighted Graph Partitioning, Trotterized Quantum Annealing, Multi-Department Joint Allocation, Critical Emergency QAOA, and ZZFeatureMap Fidelity Kernel QSVC.
          </p>
        </div>

        {/* Experiment Launcher */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 flex flex-wrap gap-3 items-center">
          <select
            value={problemType}
            onChange={(e) => setProblemType(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium"
          >
            <option value="qml_classification">QML Verification Benchmark (QSVC vs SVM vs CNN)</option>
            <option value="qaoa_routing">QAOA Vehicle Routing & Assignment</option>
            <option value="quantum_knapsack">Quantum Knapsack (Slack QUBO)</option>
            <option value="graph_partition">Quantum Weighted Graph Partitioning</option>
            <option value="quantum_annealing">Trotterized Quantum Annealing Crew Scheduling</option>
            <option value="quantum_multi_dept_allocation">Quantum Multi-Department Joint Budget Allocation</option>
            <option value="quantum_emergency_routing">Quantum Critical Hazard Emergency Prioritization</option>
          </select>

          <select
            value={deptCode}
            onChange={(e) => setDeptCode(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium"
          >
            <option value="roads">Roads & Potholes</option>
            <option value="sanitation">Sanitation (Q-Waste)</option>
            <option value="drainage">Drainage & Sewage</option>
            <option value="water">Water Supply</option>
            <option value="animal_welfare">Animal Welfare</option>
            <option value="horticulture">Horticulture & Trees</option>
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={simulateFailure} onChange={(e) => setSimulateFailure(e.target.checked)} />
            Test Classical Fallback Guard
          </label>

          <button
            onClick={runExperiment}
            disabled={running}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
          >
            <Play className="w-3.5 h-3.5" />
            {running ? "Running Quantum Circuit..." : "Execute Quantum Experiment"}
          </button>

          {errMsg && <span className="text-xs text-red-600">{errMsg}</span>}
        </div>

        {/* Interactive Live QML Evidence Verifier */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
          <div className="font-bold text-sm flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-cyan-600" />
            Live Quantum Kernel Evidence Classifier (QSVC vs RBF-SVM vs CNN-MLP)
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs items-end">
            <label className="block">
              <span className="text-[11px] text-slate-500">Quality ({qmlInput.quality_score})</span>
              <input type="range" min={0} max={1} step={0.05} value={qmlInput.quality_score} onChange={(e) => setQmlInput({ ...qmlInput, quality_score: Number(e.target.value) })} className="w-full" />
            </label>
            <label className="block">
              <span className="text-[11px] text-slate-500">Manipulation ({qmlInput.manipulation_score})</span>
              <input type="range" min={0} max={1} step={0.05} value={qmlInput.manipulation_score} onChange={(e) => setQmlInput({ ...qmlInput, manipulation_score: Number(e.target.value) })} className="w-full" />
            </label>
            <label className="block">
              <span className="text-[11px] text-slate-500">Location Match ({qmlInput.location_consistency})</span>
              <input type="range" min={0} max={1} step={0.05} value={qmlInput.location_consistency} onChange={(e) => setQmlInput({ ...qmlInput, location_consistency: Number(e.target.value) })} className="w-full" />
            </label>
            <label className="block">
              <span className="text-[11px] text-slate-500">Text Conf ({qmlInput.text_confidence})</span>
              <input type="range" min={0} max={1} step={0.05} value={qmlInput.text_confidence} onChange={(e) => setQmlInput({ ...qmlInput, text_confidence: Number(e.target.value) })} className="w-full" />
            </label>
            <label className="inline-flex items-center gap-1.5 pb-1">
              <input type="checkbox" checked={qmlInput.is_duplicate} onChange={(e) => setQmlInput({ ...qmlInput, is_duplicate: e.target.checked })} />
              Duplicate Hash
            </label>
            <button onClick={runLiveQmlSample} className="px-3 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-700 text-white font-semibold">
              Predict via QSVC
            </button>
          </div>
          {qmlSampleRes && (
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800 text-xs flex flex-wrap gap-4">
              <span>QSVC (Fidelity Kernel): <strong>{qmlSampleRes.qml_label} ({Math.round(qmlSampleRes.qml_confidence * 100)}%)</strong></span>
              <span>Classical SVM: <strong>{qmlSampleRes.classical_svm_label} ({Math.round(qmlSampleRes.classical_svm_confidence * 100)}%)</strong></span>
              <span>CNN-MLP: <strong>{qmlSampleRes.cnn_mlp_label} ({Math.round(qmlSampleRes.cnn_mlp_confidence * 100)}%)</strong></span>
            </div>
          )}
        </div>

        <div className="grid lg:grid-cols-4 gap-6">
          {/* Job History List */}
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-4 border border-slate-200 dark:border-slate-800 space-y-2 max-h-[680px] overflow-y-auto">
            <div className="font-bold text-sm">Experiment Runs ({jobs.length})</div>
            {jobs.length === 0 ? (
              <p className="text-xs text-slate-500">Click "Execute Quantum Experiment" above to run a live Qiskit Aer experiment.</p>
            ) : (
              jobs.map((j) => (
                <button
                  key={j.id}
                  onClick={() => setSelected(j)}
                  className={`w-full text-left p-2.5 rounded-xl border text-xs transition ${
                    selected?.id === j.id
                      ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-900/30"
                      : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800"
                  }`}
                >
                  <div className="font-semibold flex justify-between">
                    <span>#{j.id} {j.job_type}</span>
                    <span>{j.qubit_count}q</span>
                  </div>
                  <div className="text-[11px] text-slate-500 truncate">{j.solver_used}</div>
                  <div className="text-[11px] text-slate-400">{j.execution_time_ms} ms • Gap: {j.optimality_gap_pct}%</div>
                </button>
              ))
            )}
          </div>

          {/* Selected Experiment Telemetry */}
          <div className="lg:col-span-3 space-y-5">
            {!selected ? (
              <div className="bg-white dark:bg-slate-900 rounded-2xl p-10 border text-center text-sm text-slate-500">
                Run any quantum optimization or QML benchmark above to inspect circuits, QUBO heatmaps, Ising terms, and classical baselines.
              </div>
            ) : (
              <>
                {selected.fallback_triggered && (
                  <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 text-xs text-amber-800 dark:text-amber-200 flex items-center gap-2">
                    <TriangleAlert className="w-4 h-4 shrink-0" />
                    <span><strong>Fallback Active ({selected.solver_used}):</strong> {selected.fallback_reason}</span>
                  </div>
                )}

                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
                  {[
                    ["Solver", selected.solver_used],
                    ["Qubits", selected.qubit_count],
                    ["Circuit Depth", selected.circuit_depth],
                    ["Shots", selected.shots],
                    ["Time (ms)", selected.execution_time_ms],
                    ["Optimality Gap", `${selected.optimality_gap_pct}%`],
                  ].map(([lbl, val]) => (
                    <div key={String(lbl)} className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                      <div className="text-[11px] text-slate-500">{lbl}</div>
                      <div className="font-bold text-sm mt-0.5 truncate" title={String(val)}>{val}</div>
                    </div>
                  ))}
                </div>

                {/* Convergence & Bitstring Distribution */}
                {(selected.convergence_trace?.length > 0 || selected.measurement_distribution?.length > 0) && (
                  <div className="grid md:grid-cols-2 gap-4">
                    <div className="bg-white dark:bg-slate-900 rounded-2xl p-4 border border-slate-200 dark:border-slate-800">
                      <div className="font-bold text-xs mb-2">COBYLA / Optimizer Energy Convergence</div>
                      <div className="h-56">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={selected.convergence_trace}>
                            <XAxis dataKey="iteration" tick={{ fontSize: 10 }} />
                            <YAxis tick={{ fontSize: 10 }} />
                            <Tooltip />
                            <Line type="monotone" dataKey="expected_energy" stroke="#4f46e5" strokeWidth={2} dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="bg-white dark:bg-slate-900 rounded-2xl p-4 border border-slate-200 dark:border-slate-800">
                      <div className="font-bold text-xs mb-2">Measurement Bitstring Probability Distribution</div>
                      <div className="h-56">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={selected.measurement_distribution}>
                            <XAxis dataKey="bitstring" tick={{ fontSize: 9 }} />
                            <YAxis tick={{ fontSize: 10 }} />
                            <Tooltip />
                            <Bar dataKey="probability" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                )}

                {/* QML Benchmark Table & Fidelity Kernel Heatmap */}
                {selected.job_type === "qml_classification" && selected.classical_comparison?.qsvc && (
                  <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-4">
                    <div className="font-bold text-sm">QSVC (ZZFeatureMap Fidelity Kernel) vs Classical SVM & CNN-MLP</div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b dark:border-slate-800 text-slate-500">
                        <tr>
                          <th className="py-2">Model</th>
                          <th className="py-2">Precision</th>
                          <th className="py-2">Recall</th>
                          <th className="py-2">F1-Score</th>
                          <th className="py-2">FPR</th>
                          <th className="py-2">FRR</th>
                          <th className="py-2">Time (ms)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {[
                          ["QSVC (Qiskit Fidelity Kernel)", selected.classical_comparison.qsvc],
                          ["Classical RBF-SVM", selected.classical_comparison.classical_svm],
                          ["Classical CNN-Feature MLP", selected.classical_comparison.classical_cnn_mlp],
                        ].map(([name, m]: any) => (
                          <tr key={name}>
                            <td className="py-2 font-semibold">{name}</td>
                            <td className="py-2">{m.precision}</td>
                            <td className="py-2">{m.recall}</td>
                            <td className="py-2">{m.f1_score}</td>
                            <td className="py-2">{m.false_positive_rate}</td>
                            <td className="py-2">{m.false_rejection_rate}</td>
                            <td className="py-2">{m.execution_time_ms}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {selected.solution_decoded?.quantum_kernel_matrix_sample && (
                      <div>
                        <div className="font-semibold text-xs mb-2">Quantum Fidelity Kernel Matrix Sample (8×8)</div>
                        {renderQuboHeatmap(selected.solution_decoded.quantum_kernel_matrix_sample.map((r: number[]) => r.map((v) => Math.round(v * 100))))}
                      </div>
                    )}
                  </div>
                )}

                {/* QUBO Matrix Heatmap & Ising Hamiltonian + Quantum Circuit */}
                <div className="grid md:grid-cols-2 gap-4">
                  <div className="bg-white dark:bg-slate-900 rounded-2xl p-4 border border-slate-200 dark:border-slate-800 space-y-3">
                    <div className="font-bold text-xs flex items-center gap-1.5"><Cpu className="w-3.5 h-3.5" /> QUBO Matrix Heatmap & Ising Hamiltonian</div>
                    {selected.qubo_matrix?.length > 0 && renderQuboHeatmap(selected.qubo_matrix)}
                    <div className="text-[11px] font-mono bg-slate-50 dark:bg-slate-800 p-2.5 rounded-lg max-h-36 overflow-auto">
                      <div>Ising Offset: {selected.ising_hamiltonian?.offset}</div>
                      <div>Linear h: {JSON.stringify(selected.ising_hamiltonian?.linear_h || [])}</div>
                      <div>Quadratic J terms: {selected.ising_hamiltonian?.quadratic_J?.length || 0}</div>
                    </div>
                  </div>

                  <div className="bg-white dark:bg-slate-900 rounded-2xl p-4 border border-slate-200 dark:border-slate-800 space-y-2">
                    <div className="font-bold text-xs">Quantum Circuit & Classical Comparison</div>
                    <pre className="text-[10px] font-mono bg-slate-50 dark:bg-slate-800 p-2.5 rounded-lg max-h-56 overflow-auto">
                      {selected.circuit_summary?.circuit_text || JSON.stringify(selected.classical_comparison, null, 2)}
                    </pre>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </Layout>
  );
};
