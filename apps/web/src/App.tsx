import { motion } from 'framer-motion';
import { Lenis } from 'lenis';
import { useEffect, useRef, useState } from 'react';
import { Search, ChevronDown, ChevronUp, CheckCircle2, AlertCircle, XCircle, Terminal, Copy, ExternalLink, Github, BarChart3 } from 'lucide-react';
import './App.css';
import ReportScreen from './components/ReportScreen';

// Types
interface Citation {
  article_id: string;
  quote: string;
  status?: 'supported' | 'partial' | 'unsupported' | 'not_found';
  matched_quote?: string;
  match_score?: number;
  reason?: string;
}

interface Claim {
  text: string;
  citations: Citation[];
  verification?: Citation;
}

interface Answer {
  text: string;
  claims: Claim[];
  strategy: string;
  citations: Citation[];
  verification_summary: Record<string, number>;
  cost_usd: number;
  latency_ms: number;
  cached: boolean;
}

interface AskResponse {
  answer: Answer;
  strategy_used: string;
  question_type: string;
}

// Components
const VerificationChip = ({ status }: { status: string }) => {
  const statusConfig = {
    supported: { class: 'verification-chip--supported', label: 'Supported', icon: CheckCircle2 },
    partial: { class: 'verification-chip--partial', label: 'Partial', icon: AlertCircle },
    unsupported: { class: 'verification-chip--unsupported', label: 'Unsupported', icon: XCircle },
    not_found: { class: 'verification-chip--not_found', label: 'Not Found', icon: AlertCircle },
  };

  const config = statusConfig[status as keyof typeof statusConfig] || statusConfig.not_found;
  const Icon = config.icon;

  return (
    <span className={`verification-chip ${config.class}`}>
      <Icon size={12} />
      {config.label}
    </span>
  );
};

const CitationDrawer = ({ citation, onClose, passages }: {
  citation: Citation;
  onClose: () => void;
  passages: any[]
}) => {
  // Find matching passage for full context
  const matchingPassage = passages.find(p => p.article_id === citation.article_id);

  return (
    <motion.div
      initial={{ x: '100%' }}
      animate={{ x: 0 }}
      exit={{ x: '100%' }}
      className="fixed inset-0 z-50 flex"
      onClick={onClose}
    >
      <div className="w-full max-w-xl bg-white dark:bg-gray-900 shadow-xl flex flex-col h-full" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between p-4 border-b">
          <h3 className="text-h2 font-mono text-sm">{citation.article_id}</h3>
          <button onClick={onClose} className="p-2 hover:bg-gray-100 rounded-lg">
            <XCircle size={20} />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          <div>
            <h4 className="text-label mb-2">Cited Quote</h4>
            <div className="bg-amber-50 dark:bg-amber-900/20 p-4 rounded-lg border-l-4 border-amber-500">
              <p className="italic">"{citation.quote}"</p>
            </div>
          </div>

          {citation.matched_quote && citation.matched_quote !== citation.quote && (
            <div>
              <h4 className="text-label mb-2">Matched in Source</h4>
              <div className="bg-green-50 dark:bg-green-900/20 p-4 rounded-lg border-l-4 border-green-500">
                <p className="italic">"{citation.matched_quote}"</p>
                <p className="text-xs text-green-700 dark:text-green-400 mt-1">
                  Match score: {(citation.match_score * 100).toFixed(1)}%
                </p>
              </div>
            </div>
          )}

          {matchingPassage && (
            <div>
              <h4 className="text-label mb-2">Full Source Context</h4>
              <div className="code-block text-sm">
                {matchingPassage.text.slice(0, 2000)}
                {matchingPassage.text.length > 2000 && '...'}
              </div>
            </div>
          )}

          <div className="pt-4 border-t">
            <h4 className="text-label mb-2">Verification Status</h4>
            <VerificationChip status={citation.status || 'not_found'} />
            {citation.reason && (
              <p className="text-sm text-muted-foreground mt-2">{citation.reason}</p>
            )}
          </div>
        </div>
        <div className="p-4 border-t">
          <button onClick={onClose} className="btn btn-secondary w-full">
            Close
          </button>
        </div>
      </div>
    </motion.div>
  );
};

const ClaimCard = ({ claim, onCitationClick, passages }: {
  claim: Claim;
  onCitationClick: (citation: Citation) => void;
  passages: any[]
}) => {
  return (
    <div className="card mb-4">
      <p className="text-body mb-4">{claim.text}</p>
      {claim.citations.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {claim.citations.map((citation, i) => (
            <button
              key={i}
              onClick={() => onCitationClick(citation)}
              className="btn btn-ghost text-sm px-3 py-1.5 font-mono"
            >
              {citation.article_id}
            </button>
          ))}
        </div>
      )}
      {claim.verification && (
        <div className="mt-3 flex items-center gap-2">
          <VerificationChip status={claim.verification.status} />
          <span className="text-sm text-muted-foreground">
            {claim.verification.reason}
          </span>
        </div>
      )}
    </div>
  );
};

const AskScreen = () => {
  const [question, setQuestion] = useState('');
  const [strategy, setStrategy] = useState('auto');
  const [k, setK] = useState(5);
  const [isLoading, setIsLoading] = useState(false);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [error, setError] = useState('');
  const [showDrawer, setShowDrawer] = useState(false);
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);
  const [passages, setPassages] = useState<any[]>([]);

  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim() || isLoading) return;

    setIsLoading(true);
    setError('');
    setAnswer(null);

    try {
      const response = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, strategy, k }),
      });

      if (!response.ok) {
        throw new Error('Failed to get answer');
      }

      const data = await response.json();
      setAnswer(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleCitationClick = (citation: Citation) => {
    setSelectedCitation(citation);
    setShowDrawer(true);
  };

  return (
    <div className="min-h-screen flex flex-col">
      {/* Navigation */}
      <nav className="border-b bg-white/80 dark:bg-gray-900/80 backdrop-blur-sm sticky top-0 z-40">
        <div className="container flex items-center justify-between h-16">
          <div className="flex items-center gap-2">
            <Terminal className="w-6 h-6 text-accent" />
            <span className="text-h2 font-bold">CiteLab</span>
          </div>
          <div className="flex items-center gap-4">
            <a href="https://github.com" target="_blank" className="text-muted-foreground hover:text-foreground transition-colors">
              <Github className="w-5 h-5" />
            </a>
            <a href="/report" className="btn btn-ghost text-sm">
              <BarChart3 className="w-4 h-4 mr-1" />
              Report
            </a>
            <a href="https://github.com" target="_blank" className="btn btn-ghost text-sm">
              <ExternalLink className="w-4 h-4 mr-1" />
              GitHub
            </a>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="pt-20 pb-16">
        <div className="container">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-3xl mx-auto text-center"
          >
            <h1 className="text-display mb-6">
              The only RAG that proves its citations.
            </h1>
            <p className="text-body text-muted-foreground mb-8 max-w-2xl mx-auto">
              Ask questions about the EU AI Act. Every claim is verified against the official text with supported, partial, or unsupported status.
            </p>
          </motion.div>
        </div>
      </section>

      {/* Ask Form */}
      <section className="pb-16">
        <div className="container max-w-2xl">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="relative">
              <textarea
                ref={textareaRef}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="What is a high-risk AI system under the EU AI Act?"
                className="input h-24 resize-none"
                rows={4}
                disabled={isLoading}
              />
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <div className="flex items-center gap-2">
                <label className="text-label">Strategy</label>
                <select
                  value={strategy}
                  onChange={(e) => setStrategy(e.target.value)}
                  className="input w-auto py-1.5"
                  disabled={isLoading}
                >
                  <option value="auto">Auto (Best)</option>
                  <option value="dense">Dense</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="vectorless">Vectorless</option>
                  <option value="agentic">Agentic</option>
                </select>
              </div>

              <div className="flex items-center gap-2">
                <label className="text-label">k</label>
                <select
                  value={k}
                  onChange={(e) => setK(Number(e.target.value))}
                  className="input w-auto py-1.5"
                  disabled={isLoading}
                >
                  <option value={3}>3</option>
                  <option value={5}>5</option>
                  <option value={10}>10</option>
                </select>
              </div>

              <button
                type="submit"
                className="btn btn-primary ml-auto"
                disabled={isLoading || !question.trim()}
              >
                {isLoading ? (
                  <>
                    <motion.div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    Searching...
                  </>
                ) : (
                  <>
                    <Search className="w-4 h-4 mr-1" />
                    Ask
                  </>
                )}
              </button>
            </div>

            {error && (
              <div className="p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg text-red-700 dark:text-red-400">
                {error}
              </div>
            )}
          </form>
        </div>
      </section>

      {/* Answer */}
      {answer && (
        <section className="pb-16">
          <div className="container max-w-4xl">
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.1 }}
            >
              <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                  <span className="text-label text-accent">
                    {answer.strategy_used.toUpperCase()}
                  </span>
                  <span className="text-label text-muted-foreground">
                    {answer.question_type?.toUpperCase()}
                  </span>
                  {answer.answer.cached && (
                    <span className="text-label bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 px-2 py-0.5 rounded">
                      Cached
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <span>${answer.answer.cost_usd.toFixed(6)}</span>
                  <span>·</span>
                  <span>{answer.answer.latency_ms}ms</span>
                </div>
              </div>

              <div className="prose prose-lg dark:prose-invert max-w-none mb-8">
                {answer.answer.text.split('\n').map((paragraph, i) => (
                  <p key={i} className="mb-4">{paragraph}</p>
                ))}
              </div>

              {/* Citations */}
              {answer.answer.citations.length > 0 && (
                <div className="border-t pt-8">
                  <h3 className="text-h2 mb-4">Citations & Verification</h3>
                  <div className="space-y-3">
                    {answer.answer.citations.map((citation, i) => (
                      <motion.div
                        key={i}
                        initial={{ opacity: 0, x: -16 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ delay: i * 0.04, duration: 0.5 }}
                        className="card"
                      >
                        <div className="flex items-start justify-between gap-4">
                          <div className="flex-1">
                            <div className="flex items-center gap-2 mb-2">
                              <button
                                onClick={() => handleCitationClick(citation)}
                                className="btn btn-ghost text-sm px-3 py-1 font-mono"
                              >
                                {citation.article_id}
                              </button>
                              <VerificationChip status={citation.status || 'not_found'} />
                            </div>
                            <blockquote className="italic text-sm bg-amber-50 dark:bg-amber-900/20 p-3 rounded-lg border-l-4 border-amber-500">
                              "{citation.quote}"
                            </blockquote>
                          </div>
                          {citation.matched_quote && citation.matched_quote !== citation.quote && (
                            <div className="text-xs text-green-700 dark:text-green-400">
                              Match: {(citation.match_score! * 100).toFixed(1)}%
                            </div>
                          )}
                        </div>
                      </motion.div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Verification Summary */}
              <div className="mt-8 p-4 bg-gray-50 dark:bg-gray-800 rounded-lg">
                <h4 className="text-label mb-3">Verification Summary</h4>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(answer.answer.verification_summary).map(([status, count]) => (
                    <span key={status} className="text-sm">
                      <VerificationChip status={status} />
                      <span className="ml-1">{count}</span>
                    </span>
                  ))}
                </div>
              </div>

              <p className="mt-6 text-sm text-muted-foreground text-center">
                Not legal advice. Not a generic chatbot. Citations verified against official EU AI Act text.
              </p>
            </motion.div>
          </div>
        </section>
      )}

      {/* Footer */}
      <footer className="border-t py-12 bg-gray-50 dark:bg-gray-900">
        <div className="container">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <div>
              <h4 className="text-label mb-4">CiteLab</h4>
              <p className="text-sm text-muted-foreground">
                Eval-driven EU AI Act compliance assistant. Every claim verified against official text.
              </p>
            </div>
            <div>
              <h4 className="text-label mb-4">Resources</h4>
              <ul className="space-y-2 text-sm text-muted-foreground">
                <li><a href="#" className="hover:text-foreground transition-colors">Documentation</a></li>
                <li><a href="#" className="hover:text-foreground transition-colors">API Reference</a></li>
                <li><a href="#" className="hover:text-foreground transition-colors">MCP Server</a></li>
                <li><a href="#" className="hover:text-foreground transition-colors">GitHub</a></li>
              </ul>
            </div>
            <div>
              <h4 className="text-label mb-4">Legal</h4>
              <p className="text-sm text-muted-foreground">
                Not legal advice. Citations verified against official EU AI Act text.
              </p>
            </div>
          </div>
        </div>
      </footer>

      {/* Citation Drawer */}
      {showDrawer && selectedCitation && (
        <CitationDrawer
          citation={selectedCitation}
          onClose={() => { setShowDrawer(false); setSelectedCitation(null); }}
          passages={passages}
        />
      )}

      {/* Lenis */}
      <script
        dangerouslySetInnerHTML={{
          __html: `
            (function() {
              const lenis = new Lenis({
                duration: 1.2,
                easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
                smooth: true,
                smoothTouch: false,
              });
              function raf(time) {
                lenis.raf(time);
                requestAnimationFrame(raf);
              }
              requestAnimationFrame(raf);
            })();
          `
        }}
      />
    </div>
  );
};

export default AskScreen;