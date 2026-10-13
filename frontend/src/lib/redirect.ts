/** Only same-site paths are accepted as a post-sign-in destination (no open redirects). */
export function safeNextPath(raw: string | null): string {
  return raw && raw.startsWith('/') && !raw.startsWith('//') && !raw.startsWith('/\\') ? raw : '/'
}
