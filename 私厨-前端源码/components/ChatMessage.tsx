/**
 * 聊天消息组件
 */
import {Message} from "@/types/chat";
import {User, Bot, Loader2, ChefHat} from "lucide-react";
import {useState} from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {API_BASE} from "@/lib/api";

// 站点装饰图/图标类链接（logo、备案图标、占位图等），不渲染为参考图片
const JUNK_IMAGE_RE = /(?:beian|logo|favicon|blank\.gif|spacer|pixel\.|\/icon|icon\.|qrcode|erweima|avatar|sprite)/i;

/** 远程图片走后端代理，统一适配不同图站的防盗链（有的拒绝空 Referer，有的拒绝外站 Referer） */
function toProxyUrl(src: string): string {
    if (!/^https?:\/\//i.test(src)) return src;
    return `${API_BASE}/api/v1/image/proxy?url=${encodeURIComponent(src)}`;
}

/** Markdown 图片渲染：经后端代理抓取远程图片，加载失败时退化为可点击链接 */
function MarkdownImage({src, alt}: { src?: string; alt?: string }) {
    const [failed, setFailed] = useState(false);
    if (!src) return null;
    if (JUNK_IMAGE_RE.test(src)) {
        return <span className="text-gray-400 text-sm">暂无参考图片</span>;
    }
    if (failed) {
        return (
            <a href={src} target="_blank" rel="noopener noreferrer"
               className="text-blue-600 hover:underline text-sm">
                [图片加载失败，点击查看：{alt || "参考图片"}]
            </a>
        );
    }
    return (
        <img
            src={toProxyUrl(src)}
            alt={alt || "参考图片"}
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setFailed(true)}
            className="my-2 max-h-72 max-w-full rounded-xl border border-gray-100 shadow-sm object-cover"
        />
    );
}

interface ChatMessageProps {
    message: Message;
}

export function ChatMessage({message}: ChatMessageProps) {
    const isUser = message.role === "user";

    return (
        <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
            <div
                className={`flex gap-3 max-w-[85%] ${isUser ? "flex-row-reverse" : ""} animate-fade-in`}
            >
                {/* 头像 */}
                <div
                    className={`flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center shadow-md ${
                        isUser
                            ? "bg-gradient-to-br from-blue-400 to-blue-600"
                            : "bg-gradient-to-br from-orange-400 to-red-500"
                    }`}
                >
                    {message.loading || message.streaming ? (
                        <Loader2 size={16} className="text-white animate-spin"/>
                    ) : isUser ? (
                        <User size={16} className="text-white"/>
                    ) : (
                        <ChefHat size={16} className="text-white"/>
                    )}
                </div>

                {/* 消息内容 */}
                <div
                    className={`rounded-2xl px-4 py-3 shadow-sm ${
                        isUser
                            ? "bg-gradient-to-br from-blue-500 to-blue-600 text-white"
                            : "bg-white/90 text-gray-800 border border-gray-100"
                    }`}
                >
                    {message.imageUrl && (
                        <img
                            src={message.imageUrl}
                            alt="上传的图片"
                            className="rounded-lg mb-2 max-w-48 object-cover"
                        />
                    )}
                    {isUser ? (
                        <p className="whitespace-pre-wrap leading-relaxed">
                            {typeof message.content === 'string' ? message.content : JSON.stringify(message.content)}
                        </p>
                    ) : (
                        <ReactMarkdown
                            remarkPlugins={[remarkGfm]}
                            components={{
                                h1: ({children}) => <h1 className="text-xl font-bold mb-2 mt-3">{children}</h1>,
                                h2: ({children}) => <h2 className="text-lg font-bold mb-2 mt-3">{children}</h2>,
                                h3: ({children}) => <h3 className="text-base font-semibold mb-1 mt-2">{children}</h3>,
                                p: ({children}) => <p className="mb-2 last:mb-0">{children}</p>,
                                ul: ({children}) => <ul className="list-disc ml-4 mb-2 space-y-1">{children}</ul>,
                                ol: ({children}) => <ol className="list-decimal ml-4 mb-2 space-y-1">{children}</ol>,
                                li: ({children}) => <li className="mb-1 leading-relaxed">{children}</li>,
                                a: ({href, children}) => <a href={href} className="text-blue-600 hover:underline" target="_blank" rel="noopener noreferrer">{children}</a>,
                                img: ({src, alt}) => <MarkdownImage src={typeof src === "string" ? src : undefined} alt={alt}/>,
                                strong: ({children}) => <strong className="font-semibold">{children}</strong>,
                                em: ({children}) => <em className="italic">{children}</em>,
                                code: ({children}) => <code className="bg-gray-100 px-1.5 py-0.5 rounded text-sm font-mono">{children}</code>,
                                pre: ({children}) => <pre className="bg-gray-100 p-3 rounded-lg overflow-x-auto mb-2">{children}</pre>,
                                blockquote: ({children}) => <blockquote className="border-l-4 border-orange-300 pl-3 italic text-gray-600 mb-2">{children}</blockquote>,
                                table: ({children}) => <table className="w-full border-collapse border border-gray-300 mb-3">{children}</table>,
                                thead: ({children}) => <thead className="bg-gray-50">{children}</thead>,
                                tbody: ({children}) => <tbody>{children}</tbody>,
                                tr: ({children}) => <tr className="border-b border-gray-200">{children}</tr>,
                                th: ({children}) => <th className="border border-gray-300 px-3 py-2 text-left font-semibold bg-gray-50">{children}</th>,
                                td: ({children}) => <td className="border border-gray-300 px-3 py-2">{children}</td>,
                            }}
                        >
                            {String(message.content || "")}
                        </ReactMarkdown>
                    )}
                </div>
            </div>
        </div>
    );
}