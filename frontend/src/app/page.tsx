
"use client";

import { FormEvent, useState } from "react";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type ChatMessage = {
  id: number;
  sender: "customer" | "agent";
  text: string;
};

export default function Home() {
  const [awb, setAwb] = useState("");
  const [pincode, setPincode] = useState("");
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  async function startChat(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");

    if (!awb.trim() || !/^\d{6}$/.test(pincode.trim())) {
      setError("Please enter a valid AWB and 6-digit delivery pincode.");
      return;
    }

    setLoading(true);

    try {
      const response = await fetch(`${API_URL}/api/customer/conversations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          awb: awb.trim().toUpperCase(),
          pincode: pincode.trim(),
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to start your conversation.");
      }

      setConversationId(data.conversation_id);

      setMessages(
        (data.messages || []).map((item: { text: string }, index: number) => ({
          id: index + 1,
          sender: "agent" as const,
          text: item.text,
        }))
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function sendMessage(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const text = message.trim();
    if (!text || !conversationId || sending) return;

    setError("");
    setSending(true);

    const customerMessage: ChatMessage = {
      id: Date.now(),
      sender: "customer",
      text,
    };

    setMessages((previous) => [...previous, customerMessage]);
    setMessage("");

    try {
      const response = await fetch(
        `${API_URL}/api/conversations/${conversationId}/messages`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Message could not be sent.");
      }

      if (data.reply) {
        setMessages((previous) => [
          ...previous,
          {
            id: Date.now() + 1,
            sender: "agent",
            text: data.reply,
          },
        ]);
      } else if (data.state === "OPTED_OUT" || data.state === "HANDOFF") {
        setMessages((previous) => [
          ...previous,
          {
            id: Date.now() + 1,
            sender: "agent",
            text:
              data.state === "OPTED_OUT"
                ? "You have been opted out of delivery messages."
                : "I'm connecting you with our delivery support team.",
          },
        ]);
      }
    } catch (err) {
      setMessages((previous) =>
        previous.filter((item) => item.id !== customerMessage.id)
      );
      setMessage(text);
      setError(
        err instanceof Error ? err.message : "Something went wrong. Please try again."
      );
    } finally {
      setSending(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-950 text-white">
      <nav className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-400 text-xl text-slate-950">
            📦
          </div>
          <div>
            <h1 className="text-xl font-bold">dellivery</h1>
            <p className="text-xs text-slate-400">Delivery assistance</p>
          </div>
        </div>
        <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-2 text-xs text-emerald-300">
          ● Here to help
        </span>
      </nav>

      {!conversationId ? (
        <section className="mx-auto grid min-h-[75vh] max-w-6xl items-center gap-12 px-6 py-12 md:grid-cols-2">
          <div>
            <div className="mb-6 inline-block rounded-full border border-emerald-400/20 bg-emerald-400/10 px-4 py-2 text-sm text-emerald-300">
              Your delivery matters to us
            </div>
            <h2 className="text-5xl font-bold leading-tight md:text-6xl">
              Your delivery,
              <span className="block text-emerald-400">back on track.</span>
            </h2>
            <p className="mt-6 max-w-lg text-lg leading-8 text-slate-400">
              Missed a delivery? No worries. We can help you reschedule,
              correct your address or switch to online payment.
            </p>
            <div className="mt-10 grid grid-cols-1 gap-4 sm:grid-cols-3">
              {[
                ["📅", "Reschedule", "Choose a delivery slot"],
                ["📍", "Fix address", "Update delivery details"],
                ["💳", "Pay online", "Skip cash at delivery"],
              ].map(([icon, title, description]) => (
                <div key={title} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <span className="text-2xl">{icon}</span>
                  <p className="mt-3 text-sm font-semibold">{title}</p>
                  <p className="mt-1 text-xs text-slate-400">{description}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="mx-auto w-full max-w-md rounded-3xl border border-white/10 bg-slate-900 p-7 shadow-2xl">
            <div className="mb-7">
              <div className="mb-4 text-3xl">🚚</div>
              <h3 className="text-2xl font-bold">Let's find your order</h3>
              <p className="mt-2 text-sm leading-6 text-slate-400">
                Enter the tracking number and delivery pincode to get assistance.
              </p>
            </div>

            <form onSubmit={startChat} className="space-y-4">
              <label htmlFor="awb" className="block text-sm font-medium">
                AWB / Tracking number
              </label>
              <input
                id="awb"
                value={awb}
                onChange={(e) => setAwb(e.target.value)}
                placeholder="e.g. DLV44E5100056"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-4 outline-none focus:border-emerald-400"
                autoComplete="off"
                required
              />

              <label htmlFor="pincode" className="block text-sm font-medium">
                Delivery pincode
              </label>
              <input
                id="pincode"
                inputMode="numeric"
                maxLength={6}
                value={pincode}
                onChange={(e) => setPincode(e.target.value.replace(/\D/g, ""))}
                placeholder="6-digit pincode"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-4 outline-none focus:border-emerald-400"
                required
              />

              {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}

              <button
                disabled={loading}
                className="w-full rounded-xl bg-emerald-400 px-5 py-4 font-bold text-slate-950 hover:bg-emerald-300 disabled:opacity-60"
              >
                {loading ? "Finding your delivery..." : "Get delivery assistance →"}
              </button>
            </form>

            <p className="mt-6 text-xs leading-5 text-slate-500">
              Your details are used to verify your delivery. Never share your
              password or payment PIN.
            </p>
          </div>
        </section>
      ) : (
        <section className="mx-auto max-w-3xl px-4 py-8">
          <div className="overflow-hidden rounded-3xl border border-white/10 bg-slate-900 shadow-2xl">
            <div className="border-b border-white/10 bg-slate-800/70 p-5">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-emerald-400 text-xl text-slate-950">
                  📦
                </div>
                <div>
                  <h2 className="font-bold">Dellivery Support</h2>
                  <p className="text-xs text-emerald-300">Delivery assistance</p>
                </div>
              </div>
            </div>

            <div className="flex min-h-[420px] flex-col gap-4 p-5">
              {messages.map((item) => (
                <div
                  key={item.id}
                  className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-6 ${
                    item.sender === "customer"
                      ? "self-end rounded-br-sm bg-emerald-400 text-slate-950"
                      : "self-start rounded-bl-sm bg-slate-800 text-white"
                  }`}
                >
                  {item.text}
                </div>
              ))}
              {sending && (
                <p className="text-xs text-slate-400">Dellivery is typing...</p>
              )}
              {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
            </div>

            <form onSubmit={sendMessage} className="flex gap-2 border-t border-white/10 p-4">
              <input
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Type your message..."
                className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-sm outline-none focus:border-emerald-400"
                disabled={sending}
              />
              <button
                type="submit"
                disabled={sending || !message.trim()}
                className="rounded-xl bg-emerald-400 px-5 py-3 text-sm font-bold text-slate-950 hover:bg-emerald-300 disabled:opacity-50"
              >
                Send
              </button>
            </form>
          </div>
        </section>
      )}

      <footer className="border-t border-white/10 px-6 py-6 text-center text-xs text-slate-500">
        Dellivery · Making every delivery count.
      </footer>
    </main>
  );
}
