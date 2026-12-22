"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Lock, Send } from "lucide-react";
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

interface IdeaItem {
  idea_id: string;
  title: string;
  problem_statement?: string;
  summary?: string;
  difficulty_level?: string;
  difficulty?: string;
  status: string;
  skills?: string[];
  deliverables?: string[];
}

interface GroupItem {
  group_id: string;
  group_code: string;
}

interface IndustryMsg {
  message_id: string;
  representative_id: string;
  sender_name?: string;
  message_text: string;
  sent_at: string;
}

export default function IdeasPage() {
  const { user, hasPermission } = useAuth();
  const [ideas, setIdeas] = useState<IdeaItem[]>([]);
  const [groups, setGroups] = useState<GroupItem[]>([]);
  const [messages, setMessages] = useState<IndustryMsg[]>([]);
  const [title, setTitle] = useState("");
  const [problemStatement, setProblemStatement] = useState("");
  const [difficultyLevel, setDifficultyLevel] = useState("intermediate");
  const [skillsText, setSkillsText] = useState("Python, SQL, Power BI");
  const [msgRepId, setMsgRepId] = useState("");
  const [msgText, setMsgText] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [idList, grpList, msgList] = await Promise.all([
        apiRequest<{ items: IdeaItem[] } | IdeaItem[]>("/api/v1/ideas").then(unwrapList),
        hasPermission("groups:read")
          ? apiRequest<{ items: GroupItem[] } | GroupItem[]>("/api/v1/groups")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
        hasPermission("industry_messages:access")
          ? apiRequest<{ items: IndustryMsg[] } | IndustryMsg[]>("/api/v1/industry/messages")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
      ]);
      setIdeas(idList);
      setGroups(grpList);
      setMessages(msgList);
      if (!msgRepId) {
        if (user?.representative_ids?.length) {
          setMsgRepId(user.representative_ids[0]);
        } else if (msgList.length > 0) {
          setMsgRepId(msgList[0].representative_id);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load project ideas.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, msgRepId, user]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const submitIdea = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/ideas", {
        method: "POST",
        body: {
          title: title.trim(),
          problem_statement: problemStatement.trim(),
          difficulty_level: difficultyLevel,
          skills: skillsText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          deliverables: ["Analytical Model", "Executive Dashboard", "Final Report"],
        },
      });
      setTitle("");
      setProblemStatement("");
      setNotice("Project idea submitted for FYP Coordinator review.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit idea.");
    }
  };

  const reviewIdea = async (ideaId: string, decision: "approved" | "rejected") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/ideas/${ideaId}/review`, {
        method: "POST",
        body: { decision, reason: `Coordinator ${decision} via portal` },
      });
      setNotice(`Idea ${decision}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to review idea.");
    }
  };

  const claimIdea = async (ideaId: string) => {
    if (!groups[0]) {
      setError("You must belong to an FYP group to claim an approved idea.");
      return;
    }
    setError(null);
    try {
      await apiRequest(`/api/v1/ideas/${ideaId}/claim`, {
        method: "POST",
        body: { group_id: groups[0].group_id },
      });
      setNotice(`Idea exclusively claimed for group ${groups[0].group_code}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not claim idea.");
    }
  };

  const sendIndustryMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!msgRepId) {
      setError("Select or supply an industry representative thread first.");
      return;
    }
    setError(null);
    try {
      await apiRequest("/api/v1/industry/messages", {
        method: "POST",
        body: { representative_id: msgRepId, message_text: msgText.trim() },
      });
      setMsgText("");
      setNotice("Private industry correspondence sent.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send private message.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Project Ideas & Industry Catalog"
        subtitle="Industry-sponsored and academic project proposals with coordinator review, atomic first-claim allocation, and private coordinator–industry correspondence."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {hasPermission("ideas:submit") && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Propose a New FYP Project Idea
              </h2>
              <form onSubmit={submitIdea} className="mt-3 space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="sm:col-span-2">
                    <label className="form-label">Project Title</label>
                    <input
                      required
                      minLength={5}
                      className="form-input"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g. Dynamic Inventory Optimization for FMCG Retail"
                    />
                  </div>
                  <div>
                    <label className="form-label">Difficulty Level</label>
                    <select className="form-input" value={difficultyLevel} onChange={(e) => setDifficultyLevel(e.target.value)}>
                      <option value="beginner">Beginner</option>
                      <option value="intermediate">Intermediate</option>
                      <option value="advanced">Advanced</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className="form-label">Required Skills (comma-separated)</label>
                  <input className="form-input" value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Problem Statement &amp; Analytical Scope</label>
                  <textarea
                    required
                    minLength={20}
                    rows={3}
                    className="form-input"
                    value={problemStatement}
                    onChange={(e) => setProblemStatement(e.target.value)}
                  />
                </div>
                <button type="submit" className="btn-primary">
                  Submit Idea for Review
                </button>
              </form>
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Idea Catalog ({ideas.length})
            </h2>
            <DataTable
              rows={ideas}
              rowKey={(i) => i.idea_id}
              columns={[
                {
                  header: "Title & Problem Statement",
                  render: (i) => (
                    <div>
                      <p className="font-semibold text-navy-900 dark:text-white">{i.title}</p>
                      <p className="mt-0.5 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                        {i.problem_statement || i.summary || "—"}
                      </p>
                      {i.skills && i.skills.length > 0 && (
                        <p className="mt-1 text-[11px] text-blue-700 dark:text-blue-400">
                          Skills: {i.skills.join(", ")}
                        </p>
                      )}
                    </div>
                  ),
                },
                {
                  header: "Difficulty",
                  render: (i) => <span className="capitalize">{i.difficulty_level || i.difficulty || "—"}</span>,
                },
                { header: "Status", render: (i) => <StatusBadge status={i.status} /> },
                {
                  header: "Actions",
                  render: (i) => (
                    <div className="flex flex-wrap gap-1.5">
                      {hasPermission("ideas:review") && (i.status === "submitted" || i.status === "draft") && (
                        <>
                          <button
                            type="button"
                            onClick={() => void reviewIdea(i.idea_id, "approved")}
                            className="btn-primary px-2.5 py-1 text-xs"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => void reviewIdea(i.idea_id, "rejected")}
                            className="btn-secondary px-2.5 py-1 text-xs"
                          >
                            Reject
                          </button>
                        </>
                      )}
                      {hasPermission("ideas:claim") && i.status === "approved" && (
                        <button
                          type="button"
                          onClick={() => void claimIdea(i.idea_id)}
                          className="btn-primary px-2.5 py-1 text-xs"
                        >
                          Claim for Group
                        </button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          </section>

          {/* Strictly Private Coordinator <-> Industry Partner Correspondence */}
          {hasPermission("industry_messages:access") && (
            <section className="portal-card p-5">
              <div className="mb-3 flex items-center gap-2">
                <Lock className="h-4 w-4 text-navy-700 dark:text-blue-400" />
                <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Private Coordinator–Industry Correspondence ({messages.length})
                </h2>
              </div>
              <p className="mb-3 text-xs text-slate-500">
                Strictly isolated from students and unrelated organizations by server-side ABAC.
              </p>
              <div className="mb-4 max-h-60 space-y-2 overflow-y-auto">
                {messages.length === 0 ? (
                  <p className="text-xs text-slate-500">No private correspondence yet.</p>
                ) : (
                  messages.map((m) => (
                    <div key={m.message_id} className="rounded border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/50">
                      <div className="flex justify-between text-[11px] text-slate-500">
                        <span className="font-semibold text-navy-900 dark:text-slate-200">{m.sender_name || "Authorized Party"}</span>
                        <span>{new Date(m.sent_at).toLocaleString()}</span>
                      </div>
                      <p className="mt-1 text-slate-700 dark:text-slate-300">{m.message_text}</p>
                    </div>
                  ))
                )}
              </div>
              {msgRepId && (
                <form onSubmit={sendIndustryMessage} className="flex flex-col gap-2 sm:flex-row">
                  <input
                    required
                    className="form-input flex-1"
                    value={msgText}
                    onChange={(e) => setMsgText(e.target.value)}
                    placeholder="Write private message regarding NDA, datasets, or industry sponsorship..."
                  />
                  <button type="submit" className="btn-primary shrink-0">
                    <Send className="h-4 w-4" />
                    Send Private Message
                  </button>
                </form>
              )}
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
