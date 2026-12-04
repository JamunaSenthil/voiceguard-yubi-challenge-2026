import React, { useState } from 'react';
import { AlertCircle, CheckCircle2, Eye, EyeOff, ShieldAlert, Wrench } from 'lucide-react';
import SeverityBadge from './SeverityBadge';

function formatTime(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

function HighlightedStatement({ text, spanStart, spanEnd, highlightedText }) {
  if (!text) return null;
  let start = spanStart;
  let end = spanEnd;
  if (
    typeof start !== 'number' ||
    typeof end !== 'number' ||
    end <= start ||
    end > text.length
  ) {
    const idx = highlightedText ? text.toLowerCase().indexOf(highlightedText.toLowerCase()) : -1;
    if (idx !== -1) {
      start = idx;
      end = idx + highlightedText.length;
    } else {
      return <span>{text}</span>;
    }
  }

  return (
    <span>
      {text.slice(0, start)}
      <mark className="rounded bg-red-100 px-1 py-0.5 font-semibold text-red-900 ring-1 ring-red-300">
        {text.slice(start, end)}
      </mark>
      {text.slice(end)}
    </span>
  );
}

export default function TranscriptViewer({
  conversation,
  canReview = false,
  onReviewViolation,
  onReviewConversation,
}) {
  const [maskPii, setMaskPii] = useState(true);
  const [reviewNotes, setReviewNotes] = useState(conversation?.reviewer_notes || '');

  if (!conversation) return null;

  const violationsBySegment = {};
  for (const v of conversation.violations || []) {
    if (v.segment_id) {
      violationsBySegment[v.segment_id] = violationsBySegment[v.segment_id] || [];
      violationsBySegment[v.segment_id].push(v);
    }
  }

  return (
    <div className="space-y-5">
      {/* Header Metadata Bar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                {conversation.external_call_id}
              </span>
              <SeverityBadge level={conversation.risk_level} size="lg" />
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600 uppercase">
                {conversation.traffic_type}
              </span>
              <span className="text-xs text-slate-500">
                Channel: <strong className="text-slate-700">{conversation.channel}</strong>
              </span>
            </div>
            <h2 className="mt-2 text-lg font-bold text-slate-900">{conversation.title}</h2>
            <div className="mt-1 flex flex-wrap items-center gap-4 text-xs text-slate-500 tabular-nums">
              <span>
                Risk Score:{' '}
                <strong className="text-slate-900">
                  {conversation.risk_level === 'Inconclusive'
                    ? 'N/A'
                    : `${conversation.overall_risk_score}/100`}
                </strong>
              </span>
              <span>Duration: <strong className="text-slate-900">{conversation.duration_seconds}s</strong></span>
              <span>Pipeline Latency: <strong className="text-slate-900">{conversation.processing_latency_ms} ms</strong></span>
              <span>STT Engine: <strong className="text-slate-900">{conversation.stt_engine || 'N/A'}</strong></span>
            </div>
          </div>

          <button
            onClick={() => setMaskPii((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            {maskPii ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            {maskPii ? 'PII Masked (Show Raw)' : 'Raw View (Mask PII)'}
          </button>
        </div>

        {canReview && onReviewConversation && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
            <input
              type="text"
              value={reviewNotes}
              onChange={(e) => setReviewNotes(e.target.value)}
              placeholder="Reviewer compliance notes..."
              className="min-w-[220px] flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
            {['confirmed', 'false_positive', 'resolved'].map((st) => (
              <button
                key={st}
                onClick={() => onReviewConversation(conversation.id, st, reviewNotes)}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold capitalize transition ${
                  conversation.reviewer_status === st
                    ? 'bg-indigo-600 text-white'
                    : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {st.replace('_', ' ')}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Transcript Timeline with Speaker Attribution & Highlights */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <h3 className="mb-3 text-sm font-bold text-slate-900">
          Timestamped Speaker Transcript ({conversation.segments?.length || 0} segments)
        </h3>
        <div className="space-y-2.5">
          {(conversation.segments || []).map((seg) => {
            const segViolations = violationsBySegment[seg.id] || [];
            const isAgent = seg.speaker === 'Agent';
            const displayText = maskPii ? seg.masked_text : seg.text;

            return (
              <div
                key={seg.id}
                className={`rounded-lg border p-3 ${
                  segViolations.length > 0
                    ? 'border-red-200 bg-red-50/40'
                    : 'border-slate-200 bg-slate-50/50'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-2 py-0.5 font-semibold ${
                        isAgent
                          ? 'bg-indigo-100 text-indigo-800'
                          : seg.speaker === 'Customer'
                            ? 'bg-slate-200 text-slate-800'
                            : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      {seg.speaker}
                    </span>
                    <span className="font-mono text-slate-500 tabular-nums">
                      {formatTime(seg.start_time_sec)} - {formatTime(seg.end_time_sec)}
                    </span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[11px] text-slate-500 ring-1 ring-slate-200">
                      {seg.intent_label}
                    </span>
                  </div>
                  {segViolations.length > 0 && (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-700">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      {segViolations.length} Violation(s)
                    </span>
                  )}
                </div>
                <p className="mt-2 text-sm leading-relaxed text-slate-800">
                  {segViolations.length > 0 && !maskPii ? (
                    <HighlightedStatement
                      text={displayText}
                      spanStart={segViolations[0].span_start}
                      spanEnd={segViolations[0].span_end}
                      highlightedText={segViolations[0].highlighted_text}
                    />
                  ) : (
                    displayText
                  )}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Explainable AI Violation Cards */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        {conversation.risk_level === 'Inconclusive' && (
          <div
            role="status"
            className="mb-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Transcription quality could not be validated. Safety checks are inconclusive; this recording
              must not be treated as compliant.
            </span>
          </div>
        )}
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">
            Explainable AI Verification Findings ({conversation.violations?.length || 0})
          </h3>
          {conversation.compliance_passed && (
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="h-4 w-4" /> All Safety &amp; Invariant Checks Passed
            </span>
          )}
        </div>

        {(conversation.violations || []).length === 0 ? (
          <div
            className={`rounded-lg border p-4 text-sm ${
              conversation.risk_level === 'Inconclusive'
                ? 'border-amber-200 bg-amber-50/60 text-amber-900'
                : 'border-emerald-200 bg-emerald-50/60 text-emerald-800'
            }`}
          >
            {conversation.risk_level === 'Inconclusive'
              ? 'No findings can be confirmed because the transcript could not be validated. This is not a safe result.'
              : 'No policy violations, privacy breaches, or invariant failures were detected in this conversation.'}
          </div>
        ) : (
          <div className="space-y-3">
            {conversation.violations.map((v) => (
              <div key={v.id} className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge level={v.severity} />
                    <span className="text-sm font-bold text-slate-900">{v.category}</span>
                    <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                      {v.rule_name}
                    </span>
                    <span className="rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 uppercase">
                      {v.source_engine}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="font-semibold text-slate-700 tabular-nums">
                      Confidence: {(v.confidence * 100).toFixed(0)}%
                    </span>
                    <span className="rounded bg-slate-200 px-2 py-0.5 font-medium capitalize text-slate-700">
                      {v.status.replace('_', ' ')}
                    </span>
                  </div>
                </div>

                <div className="mt-3 grid gap-3 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Original Statement &amp; Highlighted Evidence
                    </div>
                    <p className="mt-1.5 text-sm text-slate-800">
                      {v.is_pii && maskPii ? (
                        <span className="font-mono text-xs text-slate-700">
                          {v.masked_evidence || '[REDACTED_PII]'} (unmask view to inspect raw evidence)
                        </span>
                      ) : (
                        <HighlightedStatement
                          text={v.original_statement}
                          spanStart={v.span_start}
                          spanEnd={v.span_end}
                          highlightedText={v.highlighted_text}
                        />
                      )}
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-2">
                    <div>
                      <div className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        <AlertCircle className="h-3.5 w-3.5 text-amber-600" /> Reason for Detection
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-slate-700">{v.reason}</p>
                    </div>
                    <div>
                      <div className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        <Wrench className="h-3.5 w-3.5 text-indigo-600" /> Recommended Corrective Action
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-slate-700">{v.corrective_action}</p>
                    </div>
                  </div>
                </div>

                {canReview && onReviewViolation && (
                  <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
                    {['confirmed', 'false_positive', 'mitigated'].map((st) => (
                      <button
                        key={st}
                        onClick={() => onReviewViolation(v.id, st)}
                        className={`rounded-md px-2.5 py-1 text-xs font-semibold capitalize transition ${
                          v.status === st
                            ? 'bg-indigo-600 text-white'
                            : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-100'
                        }`}
                      >
                        Mark {st.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
