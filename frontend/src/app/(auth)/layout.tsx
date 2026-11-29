import { Logo } from "@/components/ui/brand";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-chalk p-12 text-[#eef4f0] lg:flex">
        <div aria-hidden className="absolute inset-0 opacity-[0.07] [background-image:repeating-linear-gradient(to_bottom,transparent_0,transparent_31px,#fff_31px,#fff_32px)]" />
        <div className="relative">
          <div className="inline-flex rounded-2xl bg-paper px-3 py-2">
            <Logo />
          </div>
        </div>
        <blockquote className="relative max-w-md">
          <p className="font-display text-[2.1rem] leading-[1.15] tracking-[-0.02em]">
            “While we teach, we <span className="italic text-marker">learn</span>.”
          </p>
          <footer className="mt-4 text-label text-[#b9d2c7]">— Seneca</footer>
        </blockquote>
        <p className="relative text-caption text-[#b9d2c7]">Your explanations are stored as text. Audio is never recorded.</p>
      </aside>
      <main className="flex flex-col px-5 py-8 sm:px-10">
        <div className="lg:hidden">
          <Logo />
        </div>
        <div className="flex flex-1 items-center justify-center py-10">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </main>
    </div>
  );
}
