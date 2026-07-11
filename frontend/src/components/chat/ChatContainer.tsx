"use client";

/**
 * ChatContainer — The main chat experience.
 *
 * Manages:
 * - Message list display
 * - Sending messages to the backend
 * - Loading/typing state
 * - Auto-scrolling to latest message
 *
 * Receives a session_id from the parent page (created on landing).
 */

import { useState, useRef, useEffect, useCallback } from "react";
import { MessageBubble } from "./MessageBubble";
import { ChatInput } from "./ChatInput";
import { sendMessage, ChatMessage } from "@/lib/api";

interface ChatContainerProps {
  sessionId: string;
}

export function ChatContainer({ sessionId }: ChatContainerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to latest message
  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  const handleSend = useCallback(
    async (message: string) => {
      // Add user message immediately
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
          content:
            "抱歉，我现在遇到了一些问题，请稍后再试。",
        };
        setMessages((prev) => [...prev, errorMsg]);
      } finally {
        setLoading(false);
      }
    },
    [sessionId],
  );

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
