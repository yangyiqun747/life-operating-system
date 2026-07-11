/**
 * MessageBubble — Displays a single chat message.
 *
 * User messages are right-aligned with a subtle background.
 * Hope's messages are left-aligned, clean, and warm.
 */

interface MessageBubbleProps {
  role: "user" | "assistant";
  content: string;
}

export function MessageBubble({ role, content }: MessageBubbleProps) {
  const isUser = role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-4`}>
      <div
        className={`max-w-[80%] md:max-w-[70%] px-5 py-3 rounded-2xl text-sm leading-relaxed
          ${
            isUser
              ? "bg-stone-100 text-stone-700 rounded-br-md"
              : "bg-white border border-stone-100 text-stone-600 rounded-bl-md"
          }`}
      >
        <p className="whitespace-pre-wrap">{content}</p>
      </div>
    </div>
  );
}
