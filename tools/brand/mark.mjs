// The ContextOctopus logo: one octopus, drawn once.
//
// Every place that shows the logo either is generated from this file
// (build-brand-assets.mjs) or repeats its geometry verbatim and is checked
// against it (tools/verify-contextoctopus-visual-contract.mjs).
//
// The octopus has a round head, two eyes and six visible arms. Its raised arm
// holds one coral dot: the thing it keeps for you.

export const MARK = Object.freeze({
  viewBox: "0 0 64 64",
  /** Head with the eyes cut out; fill with fill-rule="evenodd". */
  body: "M15 23a16 16.5 0 1 0 32 0a16 16.5 0 1 0-32 0zM22.3 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0zM34.7 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0z",
  /** Six arms; stroke with round caps at `armWidth`, no fill. */
  arms: "M19 31C15 38 9 40 5.5 35M43 30C47 35 54.5 33.5 56 25.5M24 35C23 43 18 48 11.5 48M38 35C39 43 44 48 50.5 48M29 36C29 44 27.5 50 22.5 54.5M33 36C33 44 34.5 50 39.5 54.5",
  armWidth: 5.4,
  /** The dot the raised arm holds. Always the Pulse colour. */
  pulse: Object.freeze({ cx: 56.5, cy: 19, r: 4 }),
});

export const COLORS = Object.freeze({
  abyss: "#0b1117",
  canvas: "#f3f6f8",
  trace: "#087985",
  /** The octopus on a dark ground. */
  traceBright: "#5cc6cf",
  pulse: "#ff6652",
  steel: "#5f6f7a",
});

/** The three shapes of the mark, in `color`, for placing inside any SVG. */
export function markShapes(color) {
  return `<path fill="${color}" fill-rule="evenodd" d="${MARK.body}"/>`
    + `<path fill="none" stroke="${color}" stroke-width="${MARK.armWidth}" stroke-linecap="round" d="${MARK.arms}"/>`
    + `<circle cx="${MARK.pulse.cx}" cy="${MARK.pulse.cy}" r="${MARK.pulse.r}" fill="${COLORS.pulse}"/>`;
}

/**
 * The logo on its dark tile: favicons and application icons.
 * `inset` leaves transparent room around the tile, `radius` rounds it (0 for a
 * full-bleed maskable icon) and `scale` sizes the octopus inside it.
 */
export function tileSvg({ inset = 0, radius = 14, scale = 0.72, size = null } = {}) {
  const side = 64 - inset * 2;
  // The drawing's own centre is (31.65, 32); it lands on the tile's centre.
  const x = (32 - 31.65 * scale).toFixed(2);
  const y = (32 - 32 * scale).toFixed(2);
  const dimensions = size ? ` width="${size}" height="${size}"` : "";
  return `<svg xmlns="http://www.w3.org/2000/svg"${dimensions} viewBox="0 0 64 64">\n`
    + `  <rect x="${inset}" y="${inset}" width="${side}" height="${side}" rx="${radius}" fill="${COLORS.abyss}"/>\n`
    + `  <g transform="translate(${x} ${y}) scale(${scale})">${markShapes(COLORS.traceBright)}</g>\n`
    + `</svg>\n`;
}

/** The share card shown when a link to the website is posted somewhere. */
export function socialCardSvg() {
  const display = "'Schibsted Grotesk Variable', 'Schibsted Grotesk', 'Segoe UI', Arial, sans-serif";
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630">\n`
    + `  <rect width="1200" height="630" fill="${COLORS.canvas}"/>\n`
    + `  <g transform="translate(84 66) scale(1.25)">${markShapes(COLORS.trace)}</g>\n`
    + `  <text x="182" y="121" fill="${COLORS.abyss}" font-family="${display}" font-size="44" font-weight="600" letter-spacing="-1">ContextOctopus</text>\n`
    + `  <text x="84" y="330" fill="${COLORS.abyss}" font-family="${display}" font-size="104" font-weight="600" letter-spacing="-4.5">Keep the work.</text>\n`
    + `  <text x="84" y="444" fill="${COLORS.trace}" font-family="${display}" font-size="104" font-weight="600" letter-spacing="-4.5">Change the agent.</text>\n`
    + `  <text x="88" y="536" fill="${COLORS.steel}" font-family="${display}" font-size="32">A private home for your projects, tasks and decisions.</text>\n`
    + `</svg>\n`;
}
