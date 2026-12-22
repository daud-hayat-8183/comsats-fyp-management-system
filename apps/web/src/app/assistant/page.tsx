"use client";

import React, { useEffect, useState } from "react";
import { Bot, Send } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import { AlertBanner, PageHeader, StatusBadge } from "@/components/ui/Primitives";

interface RagStatus {
  feature_rag_enabled: boolean;
  embedding_provider: string;
  embedding_model_id: string;
  embedding_dimensions: number;
}

interface Citation {
  source_index: number;
  title: string;
  source_reference: string;
  source_location: string;
  relevance_score: number;
}

interface RagReply {
  query_id: string;
  answer: string;
  model_version: string;
  grounded: boolean;
  warning: string | null;
  citations: Citation[];
}

export default function AssistantPage() {
  const { hasPermission } = useAuth();
  const [statusInfo, setStatusInfo] = useState<RagStatus | null>(null);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState<RagReply | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Coordinator ingestion fields
  const [docTitle, setDocTitle] = useState("");
  const [docRef, setDocRef] = useState("");
  const [docText, setDocText] = useState("");
  const [ingestNotice, setIngestNotice] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<RagStatus>("/api/v1/rag/status")
      .then(setStatusInfo)
      .catch(() => setStatusInfo(null));
  }, []);

  const askQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    setAsking(true);
    setError(null);
    setReply(null);
    try {
      const res = await apiRequest<RagReply>("/api/v1/rag/query", {
        method: "POST",
        body: { question: question.trim(), top_k: 4 },
      });
      setReply(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Assistant query failed.");
    } finally {
      setAsking(false);
    }
  };

  const ingestDocument = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIngestNotice(null);
    try {
      const res = await apiRequest<{ chunks_created: number }>("/api/v1/rag/documents", {
        method: "POST",
        body: {
          title: docTitle.trim(),
          source_type: "handbook",
          source_reference: docRef.trim(),
          visibility: "role_scoped",
          content_text: docText.trim(),
          allowed_role_codes: ["student", "supervisor", "faculty_evaluator", "fyp_coordinator", "hod_committee_approver"],
          approve_immediately: true,
        },
      });
      setDocTitle("");
      setDocRef("");
      setDocText("");
      setIngestNotice(`Approved knowledge document indexed into ${res.chunks_created} ACL-scoped vector chunk(s).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to ingest knowledge document.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Permission-Filtered FYP Knowledge Assistant"
        subtitle="Independently feature-flagged RAG assistant with SQL pre-retrieval role/group ACL isolation, source citations, and prompt-injection defenses."
        actions={
          statusInfo ? (
            <StatusBadge
              status={statusInfo.feature_rag_enabled ? "active" : "draft"}
              label={statusInfo.feature_rag_enabled ? "RAG Enabled" : "RAG Feature Flag Off"}
            />
          ) : undefined
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {ingestNotice && (
        <AlertBanner tone="success" message={ingestNotice} onDismiss={() => setIngestNotice(null)} />
      )}

      <div className="space-y-6">
        <section className="portal-card p-5">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-navy-900 dark:text-white">
            <Bot className="h-4 w-4 text-blue-700" />
            <span>Ask about Official FYP Handbook Procedures, Deadlines, or Rubrics</span>
          </div>
          <form onSubmit={askQuestion} className="flex flex-col gap-3 sm:flex-row">
            <input
              required
              minLength={3}
              className="form-input flex-1"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What are the Scope Presentation acceptance thresholds and Turnitin limit?"
            />
            <button type="submit" disabled={asking} className="btn-primary shrink-0">
              <Send className="h-4 w-4" />
              {asking ? "Retrieving..." : "Ask Assistant"}
            </button>
          </form>

          {reply && (
            <div className="mt-5 space-y-4 border-t border-slate-200 pt-4 dark:border-slate-800">
              {reply.warning && <AlertBanner tone="warning" message={reply.warning} />}
              <div className="rounded-md bg-slate-50 p-4 text-sm leading-relaxed whitespace-pre-wrap text-slate-800 dark:bg-slate-800/60 dark:text-slate-100">
                {reply.answer}
              </div>
              <p className="text-[11px] text-slate-500">
                Model: <code>{reply.model_version}</code> · Query ID: <code>{reply.query_id.slice(0, 8)}</code>
              </p>

              {reply.citations.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
                    Authorized Grounding Sources ({reply.citations.length})
                  </h3>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {reply.citations.map((c) => (
                      <div
                        key={c.source_index}
                        className="rounded border border-slate-200 p-3 text-xs dark:border-slate-800"
                      >
                        <p className="font-semibold text-navy-900 dark:text-white">
                          [SOURCE {c.source_index}] {c.title}
                        </p>
                        <p className="text-slate-500">
                          {c.source_reference} · {c.source_location}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {hasPermission("rag:manage") && (
          <section className="portal-card p-5">
            <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
              Curate Approved Knowledge Document (Synthetic / Public-Approved Text Only)
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Never upload genuine confidential student records to external AI services without institutional approval.
            </p>
            <form onSubmit={ingestDocument} className="mt-3 space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="form-label">Document Title</label>
                  <input required className="form-input" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Source Reference</label>
                  <input required className="form-input" value={docRef} onChange={(e) => setDocRef(e.target.value)} />
                </div>
              </div>
              <div>
                <label className="form-label">Approved Excerpt Text</label>
                <textarea required minLength={20} rows={3} className="form-input" value={docText} onChange={(e) => setDocText(e.target.value)} />
              </div>
              <button type="submit" className="btn-primary">
                Approve &amp; Index Chunks
              </button>
            </form>
          </section>
        )}
      </div>
    </PortalShell>
  );
}
