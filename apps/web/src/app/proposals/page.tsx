"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest, unwrapList } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  DataTable,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface ProposalItem {
  proposal_id: string;
  origin: string;
  outcome: string;
  historical_batch: string | null;
  original_proposal_date: string | null;
  latest_version?: {
    proposal_version_id: string;
    version_no: number;
    title: string;
  } | null;
}

interface GroupItem {
  group_id: string;
  group_code: string;
}

interface SelfSearchResult {
  match_rank: number;
  title: string;
  batch_code: string;
  original_year: number | null;
  similarity_pct: number;
  flagged_high_similarity: boolean;
  reuse_locked_until: string | null;
}

interface SimilarityRunItem {
  run_id: string;
  search_kind: string;
  status: string;
  requested_at: string;
  matches: Array<{
    match_id: string;
    matched_title: string;
    similarity_pct: number;
    flagged: boolean;
    lock_until: string | null;
  }>;
}

export default function ProposalsPage() {
  const { user, hasPermission } = useAuth();
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [groups, setGroups] = useState<GroupItem[]>([]);
  const [simRuns, setSimRuns] = useState<SimilarityRunItem[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");

  // Student draft self-search
  const [searchTitle, setSearchTitle] = useState("");
  const [searchAbstract, setSearchAbstract] = useState("");
  const [selfResults, setSelfResults] = useState<SelfSearchResult[] | null>(null);
  const [selfDisclaimer, setSelfDisclaimer] = useState<string>("");

  // FYP-0 Scope submission
  const [scopeTitle, setScopeTitle] = useState("");
  const [scopeProblem, setScopeProblem] = useState("");
  const [scopeData, setScopeData] = useState("");
  const [scopeMethods, setScopeMethods] = useState("");
  const [scopeDeliverables, setScopeDeliverables] = useState("");
  const [scopeObj1, setScopeObj1] = useState("");
  const [scopeObj2, setScopeObj2] = useState("");

  // Live proposal version submission
  const [propTitle, setPropTitle] = useState("");
  const [propSummary, setPropSummary] = useState("");

  // Archive import (Coordinator)
  const [archTitle, setArchTitle] = useState("");
  const [archSummary, setArchSummary] = useState("");
  const [archBatch, setArchBatch] = useState("FA22-BBD");
  const [archDate, setArchDate] = useState("2024-05-15");
  const [archRef, setArchRef] = useState("DMS-Archive-2024");

  const [formalOutput, setFormalOutput] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, grpList, runs] = await Promise.all([
        apiRequest<{ items: ProposalItem[] } | ProposalItem[]>("/api/v1/proposals")
          .then(unwrapList)
          .catch(() => []),
        hasPermission("groups:read")
          ? apiRequest<{ items: GroupItem[] } | GroupItem[]>("/api/v1/groups")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
        hasPermission("similarity:manage")
          ? apiRequest<SimilarityRunItem[]>("/api/v1/similarity/runs").catch(() => [])
          : Promise.resolve([]),
      ]);
      setProposals(list);
      setGroups(grpList);
      setSimRuns(Array.isArray(runs) ? runs : []);
      if (grpList.length > 0 && !selectedGroupId) {
        setSelectedGroupId(grpList[0].group_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load proposals.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, selectedGroupId]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const submitScope = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroupId}/scopes`, {
        method: "POST",
        body: {
          title: scopeTitle.trim(),
          problem_statement: scopeProblem.trim(),
          data_description: scopeData.trim(),
          methods: scopeMethods.trim(),
          expected_deliverables: scopeDeliverables.trim(),
          objectives: [scopeObj1.trim(), scopeObj2.trim()].filter(Boolean),
          submit_now: true,
        },
      });
      setScopeTitle("");
      setScopeProblem("");
      setScopeData("");
      setScopeMethods("");
      setScopeDeliverables("");
      setScopeObj1("");
      setScopeObj2("");
      setNotice("FYP-0 Scope version recorded and submitted cleanly.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Scope submission failed.");
    }
  };

  const submitProposal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId) return;
    setError(null);
    try {
      await apiRequest("/api/v1/proposals", {
        method: "POST",
        body: {
          group_id: selectedGroupId,
          title: propTitle.trim(),
          summary: propSummary.trim(),
          submit_now: true,
        },
      });
      setPropTitle("");
      setPropSummary("");
      setNotice("Live proposal version submitted and queued for embedding.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Proposal submission failed.");
    }
  };

  const importArchive = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/proposals/archive", {
        method: "POST",
        body: {
          title: archTitle.trim(),
          summary: archSummary.trim(),
          historical_batch: archBatch.trim(),
          original_proposal_date: archDate || null,
          source_reference: archRef.trim(),
        },
      });
      setArchTitle("");
      setArchSummary("");
      setNotice("Historical archive proposal imported for 3-year reuse lock comparisons.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Archive import failed.");
    }
  };

  const runSelfSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSearching(true);
    setError(null);
    try {
      const res = await apiRequest<{
        disclaimer: string;
        provider_used: string;
        results: SelfSearchResult[];
      }>("/api/v1/similarity/self-search", {
        method: "POST",
        body: { title: searchTitle.trim(), abstract_text: searchAbstract.trim(), top_k: 5 },
      });
      setSelfResults(res.results);
      setSelfDisclaimer(`${res.disclaimer} (Provider: ${res.provider_used})`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Self-search failed.");
    } finally {
      setSearching(false);
    }
  };

  const runFormalCheck = async (proposalVersionId: string) => {
    setError(null);
    setFormalOutput(null);
    try {
      const res = await apiRequest<{
        run_id: string;
        provider_used: string;
        threshold_pct: number;
        reuse_lock_years: number;
        disclaimer: string;
        matches: Array<{ matched_title: string; similarity_pct: number; flagged: boolean }>;
      }>("/api/v1/similarity/formal-check", {
        method: "POST",
        body: { search_kind: "formal_proposal", proposal_version_id: proposalVersionId, top_k: 5 },
      });
      const flaggedCount = res.matches.filter((m) => m.flagged).length;
      setFormalOutput(
        `Run ${res.run_id.slice(0, 8)} completed (${res.provider_used}): ${res.matches.length} matches checked against ≥${res.threshold_pct}% / ${res.reuse_lock_years}-year lock (${flaggedCount} flagged). ${res.disclaimer}`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Formal similarity check failed.");
    }
  };

  const recordOverride = async (matchId: string, decision: "allow_reuse" | "reject_reuse") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/similarity/matches/${matchId}/override`, {
        method: "POST",
        body: { decision, reason: `Coordinator similarity review decision (${decision})` },
      });
      setNotice(`Similarity match override recorded (${decision}).`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Override failed.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Scopes, Proposals & Semantic Similarity"
        subtitle="FYP-0 Scopes (~500 words), live & historical archive proposals, and pgvector 1536-dim cosine similarity checking (≥75% flag, 3-year reuse lock; distinct from Turnitin)."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}
      {formalOutput && (
        <AlertBanner
          tone="info"
          title="Formal Similarity Run Complete"
          message={formalOutput}
          onDismiss={() => setFormalOutput(null)}
        />
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* Student Metadata-Only Self-Service Similarity Check */}
          {hasPermission("similarity:self_search") && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Draft Proposal Originality Check (Metadata-Only Archive Search)
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Compares your draft concept against historical FYP archives using pgvector embeddings.
                Private student names and full texts are strictly excluded.
              </p>
              <form onSubmit={runSelfSearch} className="mt-3 space-y-3">
                <div>
                  <label className="form-label">Draft Title</label>
                  <input
                    required
                    minLength={3}
                    className="form-input"
                    value={searchTitle}
                    onChange={(e) => setSearchTitle(e.target.value)}
                    placeholder="Enter your proposed FYP title"
                  />
                </div>
                <div>
                  <label className="form-label">Draft Abstract / Problem Statement</label>
                  <textarea
                    required
                    minLength={15}
                    rows={3}
                    className="form-input"
                    value={searchAbstract}
                    onChange={(e) => setSearchAbstract(e.target.value)}
                    placeholder="Describe the business problem, data source, and analytical methods..."
                  />
                </div>
                <button type="submit" disabled={searching} className="btn-primary">
                  {searching ? "Computing Vector Similarity..." : "Check Against Archive"}
                </button>
              </form>

              {selfResults && (
                <div className="mt-5 space-y-3">
                  <AlertBanner tone="warning" message={selfDisclaimer} />
                  <DataTable
                    rows={selfResults}
                    rowKey={(r) => `${r.match_rank}-${r.title}`}
                    emptyTitle="No matching archived proposals"
                    emptyDescription="No historical records matched this draft."
                    columns={[
                      { header: "Rank", render: (r) => `#${r.match_rank}` },
                      { header: "Archived Title", render: (r) => <span className="font-medium">{r.title}</span> },
                      { header: "Batch / Year", render: (r) => `${r.batch_code} (${r.original_year || "N/A"})` },
                      { header: "Cosine Similarity", render: (r) => `${r.similarity_pct.toFixed(2)}%` },
                      {
                        header: "3-Year Reuse Lock",
                        render: (r) =>
                          r.flagged_high_similarity ? (
                            <StatusBadge status="fail" label={`Flagged (until ${r.reuse_locked_until || "review"})`} />
                          ) : (
                            <StatusBadge status="pass" label="Below Flag" />
                          ),
                      },
                    ]}
                  />
                </div>
              )}
            </section>
          )}

          {/* Student / Group Scope & Proposal Submission Forms */}
          {(hasPermission("scopes:write") || hasPermission("proposals:write")) && groups.length > 0 && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {hasPermission("scopes:write") && (
                <section className="portal-card p-5">
                  <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                    Submit FYP-0 Scope Version (Section B)
                  </h2>
                  <form onSubmit={submitScope} className="mt-3 space-y-2.5">
                    <div>
                      <label className="form-label">Group</label>
                      <select className="form-input" value={selectedGroupId} onChange={(e) => setSelectedGroupId(e.target.value)}>
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>{g.group_code}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Scope Title</label>
                      <input required minLength={5} className="form-input" value={scopeTitle} onChange={(e) => setScopeTitle(e.target.value)} />
                    </div>
                    <div>
                      <label className="form-label">Problem Statement</label>
                      <textarea required minLength={10} rows={2} className="form-input" value={scopeProblem} onChange={(e) => setScopeProblem(e.target.value)} />
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div>
                        <label className="form-label">Data Description</label>
                        <input required minLength={5} className="form-input" value={scopeData} onChange={(e) => setScopeData(e.target.value)} />
                      </div>
                      <div>
                        <label className="form-label">Analytical Methods</label>
                        <input required minLength={5} className="form-input" value={scopeMethods} onChange={(e) => setScopeMethods(e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <label className="form-label">Expected Deliverables</label>
                      <input required minLength={5} className="form-input" value={scopeDeliverables} onChange={(e) => setScopeDeliverables(e.target.value)} />
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div>
                        <label className="form-label">Objective 1</label>
                        <input required minLength={5} className="form-input" value={scopeObj1} onChange={(e) => setScopeObj1(e.target.value)} />
                      </div>
                      <div>
                        <label className="form-label">Objective 2</label>
                        <input required minLength={5} className="form-input" value={scopeObj2} onChange={(e) => setScopeObj2(e.target.value)} />
                      </div>
                    </div>
                    <button type="submit" className="btn-primary">Submit Scope Version</button>
                  </form>
                </section>
              )}

              {hasPermission("proposals:write") && (
                <section className="portal-card p-5">
                  <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                    Submit Live Proposal Version
                  </h2>
                  <form onSubmit={submitProposal} className="mt-3 space-y-3">
                    <div>
                      <label className="form-label">Group</label>
                      <select className="form-input" value={selectedGroupId} onChange={(e) => setSelectedGroupId(e.target.value)}>
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>{g.group_code}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Proposal Title</label>
                      <input required minLength={5} className="form-input" value={propTitle} onChange={(e) => setPropTitle(e.target.value)} />
                    </div>
                    <div>
                      <label className="form-label">Executive Summary / Abstract</label>
                      <textarea required minLength={20} rows={5} className="form-input" value={propSummary} onChange={(e) => setPropSummary(e.target.value)} />
                    </div>
                    <button type="submit" className="btn-primary">Submit Proposal Version</button>
                  </form>
                </section>
              )}
            </div>
          )}

          {/* Coordinator Historical Archive Import */}
          {hasPermission("proposals:archive_manage") && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Import Historical Archived Proposal (For 3-Year Reuse Lock Pool)
              </h2>
              <form onSubmit={importArchive} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="form-label">Archived Title</label>
                  <input required minLength={5} className="form-input" value={archTitle} onChange={(e) => setArchTitle(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Historical Batch</label>
                  <input required className="form-input" value={archBatch} onChange={(e) => setArchBatch(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Original Proposal Date</label>
                  <input type="date" className="form-input" value={archDate} onChange={(e) => setArchDate(e.target.value)} />
                </div>
                <div className="sm:col-span-2">
                  <label className="form-label">Source Reference</label>
                  <input required className="form-input" value={archRef} onChange={(e) => setArchRef(e.target.value)} />
                </div>
                <div className="sm:col-span-3">
                  <label className="form-label">Archived Abstract / Summary</label>
                  <textarea required minLength={15} rows={2} className="form-input" value={archSummary} onChange={(e) => setArchSummary(e.target.value)} />
                </div>
                <div>
                  <button type="submit" className="btn-secondary">Import to Archive</button>
                </div>
              </form>
            </section>
          )}

          {/* Proposals Registry */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Live &amp; Historical Archive Proposals ({proposals.length})
            </h2>
            <DataTable
              rows={proposals}
              rowKey={(p) => p.proposal_id}
              columns={[
                { header: "Title", render: (p) => <span className="font-medium">{p.latest_version?.title || p.proposal_id.slice(0, 8)}</span> },
                { header: "Origin", render: (p) => <StatusBadge status={p.origin === "imported" ? "draft" : "active"} label={p.origin} /> },
                { header: "Original Date", render: (p) => p.original_proposal_date || p.historical_batch || "Live" },
                { header: "Outcome", render: (p) => <StatusBadge status={p.outcome} /> },
                {
                  header: "Similarity",
                  render: (p) =>
                    hasPermission("similarity:manage") && p.latest_version?.proposal_version_id ? (
                      <button
                        type="button"
                        onClick={() => void runFormalCheck(p.latest_version!.proposal_version_id)}
                        className="btn-secondary px-2.5 py-1 text-xs"
                      >
                        Run Formal Check
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {/* Coordinator Similarity Runs History & Reuse Overrides */}
          {hasPermission("similarity:manage") && simRuns.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Recent Similarity Check Runs ({simRuns.length})
              </h2>
              <DataTable
                rows={simRuns.slice(0, 10)}
                rowKey={(r) => r.run_id}
                columns={[
                  { header: "Kind", render: (r) => r.search_kind.replace(/_/g, " ") },
                  { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                  {
                    header: "Top Match",
                    render: (r) =>
                      r.matches[0] ? (
                        <div className="text-xs">
                          <p className="font-medium">{r.matches[0].matched_title}</p>
                          <p className="text-slate-500">
                            {r.matches[0].similarity_pct.toFixed(2)}% {r.matches[0].flagged ? "· FLAGGED" : ""}
                          </p>
                        </div>
                      ) : (
                        "—"
                      ),
                  },
                  {
                    header: "Override",
                    render: (r) =>
                      r.matches[0]?.flagged ? (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => void recordOverride(r.matches[0].match_id, "allow_reuse")}
                            className="btn-secondary px-2 py-1 text-xs"
                          >
                            Allow Reuse
                          </button>
                          <button
                            type="button"
                            onClick={() => void recordOverride(r.matches[0].match_id, "reject_reuse")}
                            className="btn-danger px-2 py-1 text-xs"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      ),
                  },
                ]}
              />
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
