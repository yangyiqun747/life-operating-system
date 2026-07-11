"use client";

/**
 * ChatInput — Message input area.
 *
 * A clean, minimal input with a send button.
 * Supports Enter to send, Shift+Enter for newline.
 */

import { useState, useRef, useCallback, KeyboardEvent } from "react";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
}

export function ChatInput({ onSend, disabled }: ChatInputProps) {
  const [message, setMessage] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = useCallback(() => {
    const trimmed = message.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setMessage("");
    // Reset textarea height
    if (inputRef.current) {
      inputRef.current.style.height = "auto";
    }
  }, [message, disabled, onSend]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend],
  );

  return (
    <div className="border-t border-stone-100 bg-white px-4 py-3">
      <div className="flex items-end gap-3 max-w-2xl mx-auto">
        <textarea
          ref={inputRef}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="说说你现在的想法..."
          rows={1}
          disabled={disabled}
          className="flex-1 resize-none rounded-xl border border-stone-200 px-4 py-3 text-sm
                     text-stone-700 placeholder-stone-300
                     focus:outline-none focus:border-stone-300 focus:ring-1 focus:ring-stone-200
                     disabled:opacity-50 disabled:cursor-not-allowed
                     bg-stone-50"
        />
        <button
          onClick={handleSend}
          disabled={disabled || !message.trim()}
          className="shrink-0 px-5 py-3 rounded-xl bg-stone-700 text-white text-sm
                     hover:bg-stone-600 transition-colors
                     disabled:opacity-30 disabled:cursor-not-allowed"
        >
          发送
        </button>
      </div>
    </div>
  );
}
