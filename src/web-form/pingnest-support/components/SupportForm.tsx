"use client";

import { useState } from "react";

const CATEGORIES = [
  { value: "general", label: "General Question" },
  { value: "technical", label: "Technical Support" },
  { value: "billing", label: "Billing Inquiry" },
  { value: "bug_report", label: "Bug Report" },
  { value: "feedback", label: "Feedback" },
];

const PRIORITIES = [
  { value: "low", label: "Low — Not urgent" },
  { value: "medium", label: "Medium — Need help soon" },
  { value: "high", label: "High — Urgent issue" },
];

type Status = "idle" | "submitting" | "success" | "error";
type PollState = "polling" | "done" | "timeout";

interface FormData {
  name: string;
  email: string;
  phone: string;
  subject: string;
  category: string;
  priority: string;
  message: string;
  reply_channels: string[];
}

interface TicketStatusData {
  ticket_id: string;
  status: string;
  created_at: string;
  resolution_notes?: string;
  response_text?: string;
}

const EMPTY_FORM: FormData = {
  name: "",
  email: "",
  phone: "",
  subject: "",
  category: "general",
  priority: "medium",
  message: "",
  reply_channels: ["webform"],
};

export default function SupportForm({
  apiBase = "/api/support",
}: {
  apiBase?: string;
}) {
  const [form, setForm] = useState<FormData>(EMPTY_FORM);
  const [status, setStatus] = useState<Status>("idle");
  const [ticketId, setTicketId] = useState<string | null>(null);
  const [ticketStatus, setTicketStatus] = useState<TicketStatusData | null>(null);
  const [pollState, setPollState] = useState<PollState>("polling");
  const [error, setError] = useState<string | null>(null);

  const handleChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const toggleReplyChannel = (channel: string) => {
    setForm((prev) => {
      const current = prev.reply_channels;
      if (channel === "webform") return prev; // webform is always checked
      const updated = current.includes(channel)
        ? current.filter((c) => c !== channel)
        : [...current, channel];
      return { ...prev, reply_channels: updated };
    });
  };

  const validate = (): string | null => {
    if (form.name.trim().length < 2) return "Name must be at least 2 characters.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email)) return "Enter a valid email address.";
    if (form.subject.trim().length < 3) return "Subject must be at least 3 characters.";
    if (form.message.trim().length < 10) return "Message must be at least 10 characters.";
    if (form.reply_channels.includes("whatsapp") && !form.phone.trim()) {
      return "Please enter your phone number to receive a WhatsApp reply.";
    }
    if (
      form.phone.trim() &&
      !/^\+?[0-9\s\-().]{7,20}$/.test(form.phone.trim())
    ) {
      return "Enter a valid phone number (e.g. +971501234567).";
    }
    return null;
  };

  const pollTicketStatus = async (id: string) => {
    setPollState("polling");
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 3000));
      try {
        const res = await fetch(`${apiBase}/ticket/${id}`);
        if (res.ok) {
          const data: TicketStatusData = await res.json();
          setTicketStatus(data);
          if (
            data.status === "resolved" ||
            data.status === "escalated" ||
            data.status === "error"
          ) {
            setPollState("done");
            return;
          }
        }
      } catch {
        // network error — keep retrying
      }
    }
    // 2-minute timeout — show fallback
    setPollState("timeout");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const validationError = validate();
    if (validationError) {
      setError(validationError);
      return;
    }

    setStatus("submitting");
    try {
      const res = await fetch(`${apiBase}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });

      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || "Submission failed. Please try again.");
      }

      const data = await res.json();
      setTicketId(data.ticket_id);
      setStatus("success");
      if (form.reply_channels.includes("webform")) {
        pollTicketStatus(data.ticket_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error.");
      setStatus("error");
    }
  };

  const replyChannelLabel = () => {
    const channels = form.reply_channels;
    const labels: string[] = [];
    if (channels.includes("webform")) labels.push("on this page");
    if (channels.includes("email")) labels.push(`at ${form.email || "your email"}`);
    if (channels.includes("whatsapp")) labels.push(`via WhatsApp${form.phone ? ` (${form.phone})` : ""}`);
    return labels.join(", ");
  };

  if (status === "success" && ticketId) {
    const wantsWebReply = form.reply_channels.includes("webform");
    return (
      <div className="max-w-2xl mx-auto p-8 bg-white rounded-2xl shadow-lg text-center">
        <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4">
          <svg className="w-8 h-8 text-green-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <h2 className="text-2xl font-bold text-gray-900 mb-2">Request Submitted!</h2>
        <p className="text-gray-500 mb-2 text-sm">
          Our AI assistant is processing your request.
        </p>
        <p className="text-blue-600 font-medium text-sm mb-6">
          You will receive a reply {replyChannelLabel()}.
        </p>

        <div className="bg-gray-50 rounded-xl p-4 mb-6 text-left">
          <p className="text-xs text-gray-400 uppercase tracking-wide mb-1">Ticket ID</p>
          <p className="font-mono text-sm font-semibold text-gray-800 break-all">{ticketId}</p>
        </div>

        {wantsWebReply && (
          <>
            {ticketStatus ? (
              <div className="mb-6 text-left space-y-4">
                <div className="bg-blue-50 rounded-xl p-4">
                  <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Status</p>
                  <span
                    className={`inline-block px-3 py-1 rounded-full text-sm font-medium ${
                      ticketStatus.status === "resolved"
                        ? "bg-green-100 text-green-700"
                        : ticketStatus.status === "escalated"
                        ? "bg-yellow-100 text-yellow-700"
                        : ticketStatus.status === "error"
                        ? "bg-red-100 text-red-700"
                        : "bg-blue-100 text-blue-700"
                    }`}
                  >
                    {ticketStatus.status === "processing" ? "⏳ Processing…" : ticketStatus.status}
                  </span>
                </div>

                {ticketStatus.response_text && (
                  <div className="bg-green-50 border border-green-200 rounded-xl p-4">
                    <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">AI Response</p>
                    <p className="text-sm text-gray-800 whitespace-pre-wrap leading-relaxed">
                      {ticketStatus.response_text}
                    </p>
                  </div>
                )}

                {ticketStatus.status === "escalated" && (
                  <div className="bg-yellow-50 border border-yellow-200 rounded-xl p-4">
                    <p className="text-sm text-yellow-800">
                      Your request has been escalated to our human support team. We&apos;ll reach out shortly.
                    </p>
                  </div>
                )}

                {ticketStatus.status === "processing" && pollState === "timeout" && (
                  <div className="bg-orange-50 border border-orange-200 rounded-xl p-4">
                    <p className="text-sm text-orange-800">
                      Processing is taking longer than usual. Check back in a few minutes or refresh the page.
                    </p>
                  </div>
                )}
              </div>
            ) : pollState === "timeout" ? (
              <div className="mb-6 bg-orange-50 border border-orange-200 rounded-xl p-4">
                <p className="text-sm text-orange-800">
                  No response yet after 2 minutes. Your ticket is still in the queue — please check back shortly.
                </p>
              </div>
            ) : (
              <p className="text-sm text-gray-400 mb-6 animate-pulse">
                ⏳ AI is processing your request — typically takes 15–30 seconds…
              </p>
            )}
          </>
        )}

        {!wantsWebReply && (
          <p className="text-sm text-gray-500 mb-6">
            Check your {form.reply_channels.filter((c) => c !== "webform").join(" and ")} for the AI response.
          </p>
        )}

        <button
          onClick={() => {
            setForm(EMPTY_FORM);
            setStatus("idle");
            setTicketId(null);
            setTicketStatus(null);
            setPollState("polling");
          }}
          className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-sm font-medium"
        >
          Submit Another Request
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto p-8 bg-white rounded-2xl shadow-lg">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Contact Support</h1>
        <p className="text-gray-500 mt-1 text-sm">
          Fill out the form and our AI-powered team will get back to you within minutes.
        </p>
      </div>

      {error && (
        <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Name */}
        <div>
          <label htmlFor="name" className="block text-sm font-medium text-gray-700 mb-1">
            Your Name <span className="text-red-500">*</span>
          </label>
          <input
            id="name" name="name" type="text" required
            value={form.name} onChange={handleChange}
            placeholder="Jane Smith"
            className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
          />
        </div>

        {/* Email */}
        <div>
          <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
            Email Address <span className="text-red-500">*</span>
          </label>
          <input
            id="email" name="email" type="email" required
            value={form.email} onChange={handleChange}
            placeholder="jane@company.com"
            className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
          />
        </div>

        {/* Phone */}
        <div>
          <label htmlFor="phone" className="block text-sm font-medium text-gray-700 mb-1">
            Phone Number{" "}
            <span className="text-gray-400 font-normal">(optional — needed for WhatsApp reply)</span>
          </label>
          <input
            id="phone" name="phone" type="tel"
            value={form.phone} onChange={handleChange}
            placeholder="+971 50 123 4567"
            className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
          />
        </div>

        {/* Subject */}
        <div>
          <label htmlFor="subject" className="block text-sm font-medium text-gray-700 mb-1">
            Subject <span className="text-red-500">*</span>
          </label>
          <input
            id="subject" name="subject" type="text" required
            value={form.subject} onChange={handleChange}
            placeholder="Brief description of your issue"
            className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
          />
        </div>

        {/* Category + Priority */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="category" className="block text-sm font-medium text-gray-700 mb-1">
              Category
            </label>
            <select
              id="category" name="category"
              value={form.category} onChange={handleChange}
              className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm bg-white"
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="priority" className="block text-sm font-medium text-gray-700 mb-1">
              Priority
            </label>
            <select
              id="priority" name="priority"
              value={form.priority} onChange={handleChange}
              className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm bg-white"
            >
              {PRIORITIES.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Message */}
        <div>
          <label htmlFor="message" className="block text-sm font-medium text-gray-700 mb-1">
            How can we help? <span className="text-red-500">*</span>
          </label>
          <textarea
            id="message" name="message" required rows={6}
            value={form.message} onChange={handleChange}
            placeholder="Describe your issue or question in detail..."
            className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm resize-none"
          />
          <p className="text-xs text-gray-400 mt-1 text-right">{form.message.length} / 1000</p>
        </div>

        {/* ── Reply Channel Preference ── */}
        <div className="border border-gray-200 rounded-xl p-4 bg-gray-50">
          <p className="text-sm font-medium text-gray-700 mb-3">
            Where would you like to receive the reply?
          </p>
          <div className="space-y-3">

            {/* Webform — always checked, disabled */}
            <label className="flex items-start gap-3 cursor-default">
              <input
                type="checkbox"
                checked={true}
                disabled
                className="mt-0.5 h-4 w-4 rounded border-gray-300 text-blue-600 cursor-default"
              />
              <div>
                <span className="text-sm font-medium text-gray-700">Instant reply on this page</span>
                <p className="text-xs text-gray-400">AI response appears below within ~5 minutes</p>
              </div>
            </label>

            {/* Email */}
            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={form.reply_channels.includes("email")}
                onChange={() => toggleReplyChannel("email")}
                className="mt-0.5 h-4 w-4 rounded border-gray-300 text-blue-600"
              />
              <div>
                <span className="text-sm font-medium text-gray-700">Via email</span>
                <p className="text-xs text-gray-400">
                  {form.email ? `Sent to ${form.email}` : "Sent to the email address above"}
                </p>
              </div>
            </label>

            {/* WhatsApp */}
            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={form.reply_channels.includes("whatsapp")}
                onChange={() => toggleReplyChannel("whatsapp")}
                className="mt-0.5 h-4 w-4 rounded border-gray-300 text-blue-600"
              />
              <div>
                <span className="text-sm font-medium text-gray-700">Via WhatsApp</span>
                <p className="text-xs text-gray-400">
                  {form.phone
                    ? `Sent to ${form.phone}`
                    : "Requires phone number above"}
                </p>
              </div>
            </label>

          </div>
        </div>

        {/* Submit */}
        <button
          type="submit"
          disabled={status === "submitting"}
          className="w-full py-3 px-4 rounded-lg font-medium text-white text-sm transition-colors bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center justify-center gap-2"
        >
          {status === "submitting" ? (
            <>
              <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Submitting...
            </>
          ) : (
            "Submit Support Request"
          )}
        </button>

        <p className="text-center text-xs text-gray-400">
          Powered by PingNest AI · Typical response time under 5 minutes
        </p>
      </form>
    </div>
  );
}
