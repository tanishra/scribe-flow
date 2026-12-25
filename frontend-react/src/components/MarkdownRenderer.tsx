import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { getApiUrl } from '../contexts/AuthContext';

interface MarkdownRendererProps { content: string; }

function ProtectedImage({ src, alt, ...props }: any) {
  const apiUrl = getApiUrl();
  const transformImageUri = (value: string) => {
    if (!value || value.startsWith('http') || value.startsWith('data:') || value.startsWith('blob:')) return value;
    const timestamp = Date.now();
    if (value.startsWith('/api/v1/assets/')) return `${apiUrl}${value}${value.includes('?') ? '&' : '?'}t=${timestamp}`;
    if (value.startsWith('/')) return `${apiUrl}${value}`;
    return `${apiUrl}/static/images/${value}?t=${timestamp}`;
  };
  return <img src={transformImageUri(src)} alt={alt || ''} {...props} />;
}


function normalizeMarkdown(content: string): string {
  const output: string[] = [];
  let fence: string | null = null;
  for (const line of content.split('\n')) {
    const stripped = line.trimStart();
    if (fence) {
      output.push(line);
      if (stripped.startsWith(fence)) fence = null;
      continue;
    }
    const opening = stripped.match(/^(```+|~~~+)/);
    if (opening) {
      fence = opening[1];
      output.push(line);
      continue;
    }
    if (/^\s{0,3}#{1,6}\s/.test(line) || line.startsWith('    ') || line.startsWith('\t')) {
      output.push(line);
      continue;
    }
    const parts = line.split(/[ \t]+(?=#{2,6}[ \t]+)/);
    if (parts.length > 1) {
      output.push(parts[0].replace(/\s+$/, ''));
      for (const part of parts.slice(1)) output.push('', part.trim());
    } else {
      output.push(line);
    }
  }
  return output.join('\n');
}

export function MarkdownRenderer({ content }: MarkdownRendererProps) {
  const normalized = normalizeMarkdown(content);
  return (
    <div className="markdown-container prose-editorial">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h1: (props) => <h1 {...props} />,
          h2: (props) => <h2 {...props} />,
          h3: (props) => <h3 {...props} />,
          p: ({ node, children, ...props }: any) => {
            const onlyImage = node?.children?.length === 1 && node.children[0]?.tagName === 'img';
            if (onlyImage) return <>{children}</>;
            return <p {...props}>{children}</p>;
          },
          a: (props) => <a target="_blank" rel="noopener noreferrer" {...props} />,
          code({ inline, className, children, ...props }: any) {
            const match = /language-(\w+)/.exec(className || '');
            return !inline && match ? (
              <div className="code-block" style={{ margin: '1.5em 0', border: '1px solid var(--line)', borderRadius: 14, overflow: 'hidden' }}>
                <div className="mono" style={{ padding: '8px 12px', borderBottom: '1px solid var(--line)', color: 'var(--muted)', fontSize: 11.5, letterSpacing: '.08em' }}>{match[1].toUpperCase()}</div>
                <SyntaxHighlighter {...props} style={atomDark} language={match[1]} PreTag="div" customStyle={{ margin: 0, padding: '16px', fontSize: '15px', background: '#090908' }}>
                  {String(children).replace(/\n$/, '')}
                </SyntaxHighlighter>
              </div>
            ) : <code className={className} {...props}>{children}</code>;
          },
          ul: (props) => <ul {...props} />,
          ol: (props) => <ol {...props} />,
          li: (props) => <li {...props} />,
          img: ({ src, alt, node, ...props }) => (
            <figure style={{ margin: '1.6em 0' }}>
              <ProtectedImage src={src} alt={alt} {...props} />
              {alt && <figcaption className="mono" style={{ color: 'var(--muted)', fontSize: 11.5, marginTop: 10, letterSpacing: '.06em' }}>{alt}</figcaption>}
            </figure>
          ),
          blockquote: (props) => <blockquote {...props} />,
          table: (props) => <table {...props} />,
          thead: (props) => <thead {...props} />,
          tbody: (props) => <tbody {...props} />,
          tr: (props) => <tr {...props} />,
          th: (props) => <th {...props} />,
          td: (props) => <td {...props} />,
        }}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
}
