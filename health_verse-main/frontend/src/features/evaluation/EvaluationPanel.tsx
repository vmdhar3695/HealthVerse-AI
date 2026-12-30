import React, { useState } from 'react';
import { MetricBarChart } from '../../components/Charts';

interface Props {
  busy: boolean;
  call: <T = unknown>(path: string) => Promise<T | null>;
}

export default function EvaluationPanel({ busy, call }: Props) {
  const [metrics, setMetrics] = useState<Record<string, unknown> | null>(null);

  const exp = (metrics?.research_experiments || {}) as Record<string, unknown>;
  const risk = (exp.E1_E3_healthtwin_risk_calibration || metrics?.risk_metrics || {}) as Record<string, Record<string, unknown>>;
  const forecast = (exp.E4_vital_forecasting_vs_persistence || metrics?.forecast_metrics || {}) as Record<string, Record<string, unknown>>;
  const causal = (exp.E5_causal_ate_recovery_dowhy || metrics?.causal_validation || {}) as Record<string, unknown>;
  const rag = (exp.E6_passport_rag_evaluation || metrics?.passport_eval || {}) as Record<string, unknown>;
  const hosp = (exp.E7_hospital_queue_priority_vs_fifo || {}) as Record<string, Record<string, unknown>>;

  const aurocItems = Object.entries(risk)
    .filter(([, v]) => typeof v?.best_model === 'string')
    .map(([k, v]) => {
      const m = v[v.best_model as string] as Record<string, number>;
      return { label: `${k} (${v.best_model})`, value: m?.auroc || 0, max: 1 };
    });

  return (
    <section>
      <h2>Phase 2 Research Experiments (E1–E7)</h2>
      <button disabled={busy} onClick={async () => setMetrics(await call<Record<string, unknown>>('/metrics'))}>
        Load All Experiment Metrics
      </button>

      {metrics && (
        <>
          <div className="risk-grid" style={{ marginTop: 14 }}>
            {aurocItems.length > 0 && <MetricBarChart title="E1/E3 Best Calibrated AUROC" items={aurocItems} />}

            {rag.numeric_extraction_accuracy != null && (
              <MetricBarChart
                title="E6 Passport RAG Verification"
                items={[
                  { label: 'Numeric Extraction', value: Number(rag.numeric_extraction_accuracy) },
                  { label: 'Answerable Citation', value: Number(rag.answerable_citation_rate || 0) },
                  { label: 'Claim Support Rate', value: Number(rag.mean_claim_support_rate || 0) },
                  { label: 'Unanswerable Abstention', value: Number(rag.unanswerable_abstention_rate || 0) },
                ]}
              />
            )}

            {causal.dowhy_ipw_ate != null && (
              <article className="risk-card">
                <strong>E5 DoWhy Causal Recovery</strong>
                <div className="meta-line">Cohort Size: <b>{String(causal.cohort_size)}</b></div>
                <div className="meta-line">True Synthetic ATE: <b>{String(causal.true_ate_risk_diff)}</b></div>
                <div className="meta-line">Naive Diff: <b>{String(causal.naive_unadjusted_diff)}</b> (err {String(causal.naive_abs_error)})</div>
                <div className="meta-line">DoWhy IPW ATE: <b>{String(causal.dowhy_ipw_ate)}</b> (err {String(causal.abs_recovery_error)})</div>
              </article>
            )}

            {hosp.fifo && hosp.priority_triage && (
              <article className="risk-card">
                <strong>E7 Priority Triage vs FIFO (SimPy)</strong>
                <div className="meta-line">FIFO Emergency Wait: <b>{String(hosp.fifo.emergency_mean_wait_minutes)} min</b></div>
                <div className="meta-line">Priority Emergency Wait: <b>{String(hosp.priority_triage.emergency_mean_wait_minutes)} min</b></div>
                <div className="meta-line">Emergency Reduction: <b>-{String(hosp.emergency_wait_reduction_min)} min</b></div>
              </article>
            )}
          </div>

          {Object.keys(forecast).length > 0 && (
            <div style={{ marginTop: 16 }}>
              <h3>E4 Vital Forecasting MAE vs Persistence</h3>
              <pre>{JSON.stringify(forecast, null, 2)}</pre>
            </div>
          )}

          <details style={{ marginTop: 14 }}>
            <summary>Raw JSON Metrics</summary>
            <pre>{JSON.stringify(metrics, null, 2)}</pre>
          </details>
        </>
      )}
    </section>
  );
}
