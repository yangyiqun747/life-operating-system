import { LandingButton } from "@/components/ui/LandingButton";
import { HealthCheck } from "@/components/ui/HealthCheck";

/**
 * Project Hope — Landing Page
 *
 * A warm, quiet entry point. The user sees the core message
 * and a single button to begin their journey.
 *
 * Clicking "开始你的旅程" creates a session and navigates to /chat.
 */
export default function LandingPage() {
  return (
    <main className="flex-1 flex flex-col items-center justify-center min-h-screen px-6 py-16 text-center bg-[#fafaf8]">
      {/* Core message */}
      <div className="max-w-lg">
        <h1 className="text-2xl md:text-3xl font-normal leading-relaxed text-stone-700 tracking-wide">
          有时候，我们不是没有答案
        </h1>
        <p className="mt-3 text-lg md:text-xl font-normal leading-relaxed text-stone-500">
          而是还没有真正理解自己
        </p>
      </div>

      {/* Divider */}
      <div className="mt-10 w-16 h-px bg-stone-300" />

      {/* Sub message */}
      <p className="mt-8 max-w-md text-sm leading-relaxed text-stone-400">
        Project Hope 陪你整理想法，理解经历，
        <br />
        慢慢找到属于自己的方向。
      </p>

      {/* Primary action — Client Component for interactivity */}
      <LandingButton />

      {/* Health check widget */}
      <HealthCheck />
    </main>
  );
}
