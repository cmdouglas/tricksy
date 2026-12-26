/** Moves something on the page, unless the player has asked their device for less of that. */
export function animate(
  element: Element | null | undefined,
  frames: PropertyIndexedKeyframes,
  timing: KeyframeAnimationOptions = {},
): Animation | undefined {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
  return element?.animate(frames, { duration: 160, easing: "ease-out", ...timing });
}
