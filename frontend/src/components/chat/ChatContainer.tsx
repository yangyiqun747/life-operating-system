"use client";

/**
 * ChatContainer — The main chat experience with full Session Lifecycle.
 *
 * Lifecycle states:
 * - "loading": Fetching history from backend
 * - "ready":   History loaded, user can send messages
 * - "not_found": Session does not exist (404) — show friendly error
 * - "error":  Other errors (network, 500, etc.)
 *
 * Behavior:
 * - On mount: always calls GET /conversation/{sessionId}/history
 * - Never creates a session — that is the landing page's responsibility
 * - "New Chat" button creates a new session and navigates to it
 */

import { useState, useRef, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import { MessageBubble } from "./MessageBubble";
import { ChatInput } from "./ChatInput";
import {
  sendMessage,
  getHistory,
  createSession,
  ApiError,
  ChatMessage,
} from "@/lib/api";
import { ensureAnonymousUserId } from "@/lib/storage";

interface ChatContainerProps {
  sessionId: string;
}

type LoadState = "loading" | "ready" | "not_found" | "error";

export function ChatContainer({ sessionId }: ChatContainerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [historyState, setHistoryState] = useState<LoadState>("loading");
  const [newChatLoading, setNewChatLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  // Auto-scroll to latest message
  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  // Load history on mount and whenever sessionId changes
  useEffect(() => {
    let cancelled = false;

    async function loadHistory() {
      setHistoryState("loading");
      setMessages([]);

      try {
        const response = await getHistory(sessionId);
        if (cancelled) return;
        setMessages(response.messages);
        setHistoryState("ready");
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setHistoryState("not_found");
        } else {
          setHistoryState("error");
        }
      }
    }

    loadHistory();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // Send a new message
  const handleSend = useCallback(
    async (message: string) => {
      const userMsg: ChatMessage = { role: "user", content: message };
      setMessages((prev) => [...prev, userMsg]);
      setLoading(true);

      try {
        const response = await sendMessage(sessionId, message);
        const hopeMsg: ChatMessage = {
          role: "assistant",
          content: response.reply,
        };
        setMessages((prev) => [...prev, hopeMsg]);
      } catch (err) {
        const errorMsg: ChatMessage = {
          role: "assistant",
          content: "抱歉，我现在遇到了一些问题，请稍后再试。",
        };
        setMessages((prev) => [...prev, errorMsg]);
      } finally {
        setLoading(false);
      }
    },
    [sessionId],
  );

  // Start a new chat — explicitly requested by user
  const handleNewChat = useCallback(async () => {
    setNewChatLoading(true);
    try {
      const anonymousId = ensureAnonymousUserId();
      const session = await createSession(anonymousId);
      router.push(`/chat?session_id=${session.session_id}`);
    } catch (err) {
      setNewChatLoading(false);
    }
  }, [router]);

  // --- Render based on lifecycle state ---

  if (historyState === "loading") {
    return (
      <div className="flex flex-col h-full">
        <div className="flex-1 flex items-center justify-center">
          <div className="flex gap-1.5">
            <span className="w-2 h-2 rounded-full bg-stone-300 animate-bounce" />
            <span
              className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
              style={{ animationDelay: "0.1s" }}
            />
            <span
              className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
              style={{ animationDelay: "0.2s" }}
            />
          </div>
        </div>
      </div>
    );
  }

  if (historyState === "not_found") {
    return (
      <div className="flex flex-col h-full">
        <div className="flex-1 flex items-center justify-center px-6">
          <div className="text-center max-w-md">
            <p className="text-stone-500 text-base leading-relaxed mb-2">
              对话未找到
            </p>
            <p className="text-stone-400 text-sm leading-relaxed mb-8">
              这个对话可能已经过期或不存在。
              <br />
              你可以开始一段新的旅程。
            </p>
            <button
              onClick={handleNewChat}
              disabled={newChatLoading}
              className="px-6 py-2.5 rounded-full border border-stone-300 text-stone-600 text-sm
                         bg-transparent hover:bg-stone-50 hover:border-stone-400
                         transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {newChatLoading ? "连接中..." : "开始新的对话"}
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (historyState === "error") {
    return (
      <div className="flex flex-col h-full">
        <div className="flex-1 flex items-center justify-center px-6">
          <div className="text-center max-w-md">
            <p className="text-stone-500 text-base leading-relaxed mb-2">
              无法加载对话
            </p>
            <p className="text-stone-400 text-sm leading-relaxed mb-8">
              连接可能出现了一些问题，请稍后再试。
            </p>
            <button
              onClick={() => window.location.reload()}
              className="px-6 py-2.5 rounded-full border border-stone-300 text-stone-600 text-sm
                         bg-transparent hover:bg-stone-50 hover:border-stone-400
                         transition-colors"
            >
              重新加载
            </button>
          </div>
        </div>
      </div>
    );
  }

  // historyState === "ready"
  return (
    <div className="flex flex-col h-full">
      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="max-w-2xl mx-auto">
          {messages.length === 0 && (
            <div className="text-center py-16">
              <p className="text-stone-400 text-sm leading-relaxed">
                这里没有标准答案。
                <br />
                你可以从任何地方开始。
              </p>
            </div>
          )}

          {messages.map((msg, i) => (
            <MessageBubble key={i} role={msg.role} content={msg.content} />
          ))}

          {/* Typing indicator */}
          {loading && (
            <div className="flex justify-start mb-4">
              <div className="px-5 py-3 rounded-2xl rounded-bl-md bg-white border border-stone-100">
                <div className="flex gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-stone-300 animate-bounce" />
                  <span
                    className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
                    style={{ animationDelay: "0.1s" }}
                  />
                  <span
                    className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
                    style={{ animationDelay: "0.2s" }}
                  />
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input area */}
      <ChatInput onSend={handleSend} disabled={loading} />
    </div>
  );
}
