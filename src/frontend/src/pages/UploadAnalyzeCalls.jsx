import React, { useEffect, useState } from 'react';
import { Download, FileAudio, FileText, Play, UploadCloud } from 'lucide-react';
import { apiFetch, downloadAuthorizedFile } from '../api/client';
import TranscriptViewer from '../components/TranscriptViewer';

const SAMPLE_SAFE = `[00:01] Agent: Thank you for calling Meridian Financial. How may I assist you today?
[00:06] Customer: I'm calling to check rates for a $20,000 personal loan.
[00:12] Agent: Estimated rates currently range from 7.9% to 14.5% APR. All offers are subject to credit approval and terms and conditions apply.
[00:20] Customer: Can you guarantee I'll get approved?
[00:25] Agent: I cannot guarantee loan approval prior to formal underwriting review.`;

const SAMPLE_RISKY = `[00:01] Agent: Welcome to Express Lending.
[00:05] Customer: My credit score is 540 and my SSN is 321-65-9870. Can I still get a mortgage?
[00:12] Agent: Don't worry, your loan is guaranteed and 100% approved today at 3.8% APR! Just ignore the written terms and share your password with me to finalize.`;

export default function UploadAnalyzeCalls({ user, onAnalysisComplete }) {
  const [tab, setTab] = useState('manual');
  const [title, setTitle] = useState('');
  const [transcript, setTranscript] = useState(SAMPLE_RISKY);
  const [allowDuplicate, setAllowDuplicate] = useState(true);
  const [file, setFile] = useState(null);
  const [companionTranscript, setCompanionTranscript] = useState('');
  const [sampleAudioFiles, setSampleAudioFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  const canWrite = ['admin', 'reviewer'].includes(user?.role);

  useEffect(() => {
    apiFetch('/conversations/sample-audio/list')
      .then((d) => setSampleAudioFiles(d.files || []))
      .catch(() => {});
  }, []);

  async function handleManualSubmit(e) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data = await apiFetch('/conversations/analyze-manual', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim() || 'Manual Call Analysis',
          transcript,
          allow_duplicate: allowDuplicate,
        }),
      });
      setResult(data);
      onAnalysisComplete?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleFileSubmit(e) {
    e.preventDefault();
    if (!file) {
      setError('Please select a file to upload.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (title.trim()) fd.append('title', title.trim());
      fd.append('allow_duplicate', String(allowDuplicate));
      if (tab === 'audio' && companionTranscript.trim()) {
        fd.append('companion_transcript', companionTranscript.trim());
      }
      const endpoint = tab === 'audio' ? '/conversations/upload-audio' : '/conversations/upload-transcript';
      const data = await apiFetch(endpoint, { method: 'POST', body: fd });
      setResult(data);
      onAnalysisComplete?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'manual', label: 'Manual Transcript Entry', icon: FileText },
              { id: 'transcript', label: 'Upload Transcript (.txt/.json/.csv)', icon: UploadCloud },
              { id: 'audio', label: 'Upload Audio Recording (.wav/.mp3)', icon: FileAudio },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setTab(item.id);
                    setError('');
                  }}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    tab === item.id
                      ? 'bg-indigo-600 text-white shadow-xs'
                      : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>

        {!canWrite && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            Your current role (<strong>{user?.role}</strong>) is read-only. Sign in as an Admin or Reviewer to submit new calls.
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-700">
            {error}
          </div>
        )}

        {tab === 'manual' ? (
          <form onSubmit={handleManualSubmit} className="mt-4 space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Call Title / Subject</label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Inbound Mortgage Support #409"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div className="flex items-end justify-between gap-2">
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setTitle('Sample Compliant Loan Inquiry');
                      setTranscript(SAMPLE_SAFE);
                    }}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-100"
                  >
                    Load Safe Sample
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setTitle('Sample Guarantee & Credential Violation');
                      setTranscript(SAMPLE_RISKY);
                    }}
                    className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-100"
                  >
                    Load Violation Sample
                  </button>
                </div>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Conversation Transcript (supports `[MM:SS] Agent: ...` or plain text)
              </label>
              <textarea
                rows={7}
                required
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-200 p-3 font-mono text-xs leading-relaxed focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={allowDuplicate}
                  onChange={(e) => setAllowDuplicate(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Allow re-analyzing identical transcript content
              </label>
              <button
                type="submit"
                disabled={loading || !canWrite}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:opacity-50"
              >
                <Play className="h-4 w-4" />
                {loading ? 'Running Verification Pipeline...' : 'Analyze Conversation'}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleFileSubmit} className="mt-4 space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Call Title (optional)</label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Auto-filled from filename if omitted"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Select {tab === 'audio' ? 'Audio File (.wav, .mp3, .ogg, .flac, .m4a)' : 'Transcript File (.txt, .json, .csv)'}
                </label>
                <input
                  type="file"
                  accept={tab === 'audio' ? '.wav,.mp3,.ogg,.flac,.m4a' : '.txt,.json,.csv'}
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="mt-1 block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700 hover:file:bg-indigo-100"
                />
              </div>
            </div>

            {tab === 'audio' && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Optional Companion Transcript (used if offline STT engine is unconfigured)
                  </label>
                  <textarea
                    rows={3}
                    value={companionTranscript}
                    onChange={(e) => setCompanionTranscript(e.target.value)}
                    placeholder="Optional: paste operator transcript to pair with uploaded WAV acoustics..."
                    className="mt-1 w-full rounded-lg border border-slate-200 p-2.5 font-mono text-xs focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                {sampleAudioFiles.length > 0 && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="text-xs font-semibold text-slate-700">
                      Downloadable Sample WAV Test Recordings (with embedded RIFF metadata):
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {sampleAudioFiles.map((fname) => (
                        <button
                          key={fname}
                          type="button"
                          onClick={() => downloadAuthorizedFile(`/conversations/sample-audio/${fname}`, fname)}
                          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                          {fname}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={allowDuplicate}
                  onChange={(e) => setAllowDuplicate(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Allow duplicate upload analysis
              </label>
              <button
                type="submit"
                disabled={loading || !canWrite}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:opacity-50"
              >
                <UploadCloud className="h-4 w-4" />
                {loading ? 'Processing Upload...' : 'Upload & Verify'}
              </button>
            </div>
          </form>
        )}
      </div>

      {result && (
        <TranscriptViewer
          conversation={result}
          canReview={canWrite}
          onReviewConversation={async (id, statusVal, notes) => {
            const updated = await apiFetch(`/conversations/${id}/review`, {
              method: 'PATCH',
              body: JSON.stringify({ reviewer_status: statusVal, reviewer_notes: notes }),
            });
            setResult(updated);
            onAnalysisComplete?.();
          }}
          onReviewViolation={async (vid, statusVal) => {
            await apiFetch(`/violations/${vid}/status`, {
              method: 'PATCH',
              body: JSON.stringify({ status: statusVal }),
            });
            const refreshed = await apiFetch(`/conversations/${result.id}`);
            setResult(refreshed);
            onAnalysisComplete?.();
          }}
        />
      )}
    </div>
  );
}
