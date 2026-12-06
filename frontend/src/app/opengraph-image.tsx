import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { ImageResponse } from "next/og";

export const alt = "Explanix — Learn by teaching. A voice-first learning companion.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// Read at module level (as in the Next docs) so the image can be prerendered.
const logoSrc = `data:image/png;base64,${(await readFile(join(process.cwd(), "public/logo.png"))).toString("base64")}`;

/** Social preview card in the brand palette. */
export default async function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "72px 80px",
          background: "#f6f3ec",
          color: "#1d1b17",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          {/* eslint-disable-next-line @next/next/no-img-element -- ImageResponse needs a plain img */}
          <img src={logoSrc} width={72} height={72} alt="" style={{ borderRadius: 16 }} />
          <span style={{ fontSize: 40, fontWeight: 600 }}>Explanix</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ display: "flex", fontSize: 96, fontWeight: 700, letterSpacing: -3, lineHeight: 1 }}>
            Learn by&nbsp;
            <span style={{ background: "#f3d27a", padding: "0 12px", borderRadius: 8, fontStyle: "italic" }}>teaching.</span>
          </div>
          <div style={{ display: "flex", fontSize: 34, color: "#5b564c", maxWidth: 900, lineHeight: 1.35 }}>
            Explain a concept out loud. Explanix finds the gaps and only helps when you ask.
          </div>
        </div>
        <div style={{ display: "flex", fontSize: 26, color: "#1f5a45", fontWeight: 600 }}>A voice-first learning companion</div>
      </div>
    ),
    size,
  );
}
