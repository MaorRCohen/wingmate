// Whether the browser can draw WebGL at all. The class check is enough to decide whether to try: if
// the GPU then refuses a context, the stage fails and the poster stays.
export function hasWebGL(): boolean {
  return typeof WebGL2RenderingContext !== "undefined" || typeof WebGLRenderingContext !== "undefined";
}
