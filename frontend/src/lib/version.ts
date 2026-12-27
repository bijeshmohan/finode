/** finode's version on the web is the name of its built file, which changes with every build ("index-B1x2y3"). */
export function appVersion(): string {
  const entry = document
    .querySelector<HTMLScriptElement>('script[type="module"][src^="/assets/"]')
    ?.getAttribute("src");
  return (entry?.replace(/^\/assets\/|\.js$/g, "") ?? "development").replace(/[^\w.-]/g, "_").slice(0, 60);
}
