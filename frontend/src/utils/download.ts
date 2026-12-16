import type { Stage6GeneratedPost } from '../types/post';

export function buildSafeFilename(topic: string | undefined, ext: 'txt' | 'md'): string {
  const base = (topic || 'linkedin-post')
    .replace(/[\\/:*?"<>|]+/g, ' ')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return `${base || 'linkedin-post'}.${ext}`;
}

export function formatPostDownloadBody(
  post: Pick<
    Stage6GeneratedPost,
    'topic' | 'content' | 'edited_content' | 'hashtags' | 'provider' | 'model' | 'tone' | 'post_format' | 'created_at'
  >,
  format: 'txt' | 'md',
): string {
  const activeBody = post.edited_content ?? post.content;
  const tagsLine = post.hashtags.length > 0 ? post.hashtags.join(' ') : '';

  if (format === 'md') {
    const lines = [
      `# ${post.topic || 'LinkedIn Post'}`,
      '',
      `- **Format:** ${post.post_format}`,
      `- **Tone:** ${post.tone}`,
      `- **Provider / Model:** ${post.provider} (${post.model})`,
      `- **Created:** ${post.created_at}`,
      post.edited_content ? '- **Version:** User-edited draft' : '- **Version:** Original AI draft',
      '',
      '---',
      '',
      activeBody,
    ];
    if (tagsLine) {
      lines.push('', tagsLine);
    }
    return lines.join('\n');
  }

  return tagsLine ? `${activeBody}\n\n${tagsLine}` : activeBody;
}

export function triggerTextDownload(content: string, filename: string, format: 'txt' | 'md'): void {
  const mime = format === 'md' ? 'text/markdown;charset=utf-8' : 'text/plain;charset=utf-8';
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = 'noopener';
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}
