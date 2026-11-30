import { motion } from 'framer-motion';
import { BarChart3, TrendingUp, Target, Clock, DollarSign, CheckCircle2, AlertCircle, XCircle, Download, ChevronDown } from 'lucide-react';
import { useState } from 'react';
import './ReportScreen.css';

interface VerdictData {
  question_type: string;
  winner: string;
  runner_up: string | null;
  metrics: Record<string, {
    hit_at_1: number;
    hit_at_3: number;
    hit_at_5: number;
    mrr: number;
    avg_latency_ms: number;
    avg_cost_usd: number;
    verification_green_rate: number;
    verification_red_rate: number;
  }>;
}

const sampleVerdict: VerdictData = {
  question_type: 'definition',
  winner: 'hybrid',
  runner_up: 'dense',
  metrics: {
    dense: {
      hit_at_1: 0.62,
      hit_at_3: 0.78,
      hit_at_5: 0.85,
      mrr: 0.71,
      avg_latency_ms: 420,
      avg_cost_usd: 0.0012,
      verification_green_rate: 0.68,
      verification_red_rate: 0.12,
    },
    hybrid: {
      hit_at_1: 0.74,
      hit_at_3: 0.88,
      hit_at_5: 0.94,
      mrr: 0.82,
      avg_latency_ms: 680,
      avg_cost_usd: 0.0021,
      verification_green_rate: 0.81,
      verification_red_rate: 0.06,
    },
    vectorless: {
      hit_at_1: 0.45,
      hit_at_3: 0.65,
      hit_at_5: 0.72,
      mrr: 0.55,
      avg_latency_ms: 1200,
      avg_cost_usd: 0.0035,
      verification_green_rate: 0.58,
      verification_red_rate: 0.18,
    },
    agentic: {
      hit_at_1: 0.68,
      hit_at_3: 0.82,
      hit_at_5: 0.90,
      mrr: 0.76,
      avg_latency_ms: 2100,
      avg_cost_usd: 0.0058,
      verification_green_rate: 0.75,
      verification_red_rate: 0.09,
    },
  },
};

const strategies = ['dense', 'hybrid', 'vectorless', 'agentic'] as const;
const metrics = [
  { key: 'hit_at_1', label: 'Hit@1', format: (v: number) => (v * 100).toFixed(1) + '%', higher: true },
  { key: 'hit_at_3', label: 'Hit@3', format: (v: number) => (v * 100).toFixed(1) + '%', higher: true },
  { key: 'hit_at_5', label: 'Hit@5', format: (v: number) => (v * 100).toFixed(1) + '%', higher: true },
  { key: 'mrr', label: 'MRR', format: (v: number) => v.toFixed(3), higher: true },
  { key: 'avg_latency_ms', label: 'Latency (ms)', format: (v: number) => v.toLocaleString(), higher: false },
  { key: 'avg_cost_usd', label: 'Cost ($)', format: (v: number) => v.toFixed(6), higher: false },
  { key: 'verification_green_rate', label: 'Green Rate', format: (v: number) => (v * 100).toFixed(1) + '%', higher: true },
  { key: 'verification_red_rate', label: 'Red Rate', format: (v: number) => (v * 100).toFixed(1) + '%', higher: false },
];

const StrategyCard = ({ name, data, isWinner, isRunnerUp }: {
  name: string;
  data: typeof sampleVerdict.metrics.dense;
  isWinner: boolean;
  isRunnerUp: boolean;
}) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: strategies.indexOf(name as any) * 0.1 }}
      className={`card relative overflow-hidden ${isWinner ? 'ring-2 ring-green-500' : ''} ${isRunnerUp ? 'ring-2 ring-amber-500' : ''}`}
    >
      {isWinner && (
        <div className="absolute top-0 left-0 right-0 h-1 bg-green-500" />
      )}
      {isRunnerUp && (
        <div className="absolute top-0 left-0 right-0 h-1 bg-amber-500" />
      )}

      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <span className="text-label font-mono">{name.toUpperCase()}</span>
          {isWinner && (
            <span className="verification-chip verification-chip--supported">
              <CheckCircle2 size={10} /> Winner
            </span>
          )}
          {isRunnerUp && !isWinner && (
            <span className="verification-chip verification-chip--partial">
              Runner-up
            </span>
          )}
        </div>
      </div>

      <div className="space-y-3">
        {metrics.map((metric) => {
          const value = data[metric.key as keyof typeof data];
          const formatted = metric.format(value);
          const values = strategies.map(s => sampleVerdict.metrics[s][metric.key]);
          const best = metric.higher ? Math.max(...values) : Math.min(...values);
          const isBest = value === best;

          return (
            <div key={metric.key} className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-800 last:border-0">
              <span className="text-sm text-muted-foreground">{metric.label}</span>
              <div className="flex items-center gap-2">
                <span className={`text-sm font-mono font-medium ${isBest ? 'text-green-600 dark:text-green-400' : ''}`}>
                  {formatted}
                </span>
                {isBest && <TrendingUp className="w-4 h-4 text-green-500" />}
              </div>
            </div>
          );
        })}
      </div>
    </motion.div>
  );
};

const MetricComparison = () => {
  const [sortBy, setSortBy] = useState('verification_green_rate');
  const [sortDesc, setSortDesc] = useState(true);

  const sortedStrategies = [...strategies].sort((a, b) => {
    const aVal = sampleVerdict.metrics[a][sortBy];
    const bVal = sampleVerdict.metrics[b][sortBy];
    const metric = metrics.find(m => m.key === sortBy);
    if (!metric) return 0;
    return sortDesc
      ? (metric.higher ? bVal - aVal : aVal - bVal)
      : (metric.higher ? aVal - bVal : bVal - aVal);
  });

  const handleSort = (key: string) => {
    if (sortBy === key) {
      setSortDesc(!sortDesc);
    } else {
      setSortBy(key);
      const metric = metrics.find(m => m.key === key);
      setSortDesc(metric?.higher ?? true);
    }
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200 dark:border-gray-700">
            <th className="text-left py-3 px-4 font-medium text-muted-foreground">Strategy</th>
            {metrics.map(metric => (
              <th
                key={metric.key}
                className="text-right py-3 px-4 font-medium text-muted-foreground cursor-pointer hover:text-foreground select-none"
                onClick={() => handleSort(metric.key)}
              >
                <div className="flex items-center justify-end gap-1">
                  <span>{metric.label}</span>
                  {sortBy === metric.key && (
                    <ChevronDown className={`w-4 h-4 ${sortDesc ? '' : 'rotate-180'}`} />
                  )}
                </div>
              </th>
            ))}
        </thead>
        <tbody>
          {sortedStrategies.map((name, i) => {
            const data = sampleVerdict.metrics[name];
            const isWinner = name === sampleVerdict.winner;
            const isRunnerUp = name === sampleVerdict.runner_up;
            return (
              <tr
                key={name}
                className={`border-b border-gray-100 dark:border-gray-800 ${isWinner ? 'bg-green-50 dark:bg-green-900/20' : ''} ${isRunnerUp && !isWinner ? 'bg-amber-50 dark:bg-amber-900/20' : ''}`}
              >
                <td className="py-3 px-4 font-mono font-medium">
                  <div className="flex items-center gap-2">
                    <span className="text-label">{name.toUpperCase()}</span>
                    {isWinner && (
                      <span className="verification-chip verification-chip--supported">
                        <CheckCircle2 size={10} /> Winner
                      </span>
                    )}
                    {isRunnerUp && !isWinner && (
                      <span className="verification-chip verification-chip--partial">
                        Runner-up
                      </span>
                    )}
                  </div>
                </td>
                {metrics.map(metric => {
                  const value = data[metric.key as keyof typeof data];
                  const formatted = metric.format(value);
                  const values = strategies.map(s => sampleVerdict.metrics[s][metric.key]);
                  const best = metric.higher ? Math.max(...values) : Math.min(...values);
                  const isBest = value === best;
                  return (
                    <td key={metric.key} className="text-right py-3 px-4">
                      <span className={`font-mono font-medium ${isBest ? 'text-green-600 dark:text-green-400' : ''}`}>
                        {formatted}
                        {isBest && <TrendingUp className="w-4 h-4 text-green-500 inline-block ml-1" />}
                      </span>
                    </td>
                  ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};

const ReportScreen = () => {
  const [activeTab, setActiveTab] = useState<'overview' | 'detail' | 'export'>('overview');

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
            <a href="/" className="text-muted-foreground hover:text-foreground transition-colors">
              <ChevronDown className="w-5 h-5" />
              Back to Ask
            </a>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="pt-16 pb-8">
        <div className="container">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-3xl mx-auto text-center"
          >
            <h1 className="text-display mb-4">
              Retrieval Verdict
            </h1>
            <p className="text-body text-muted-foreground mb-8 max-w-2xl mx-auto">
              Comparative benchmark of four retrieval strategies on 80 EU AI Act questions.
              Metrics computed on frozen golden set with span-verified citations.
            </p>
          </motion.div>
        </div>
      </section>

      {/* Tabs */}
      <div className="container pb-16">
        <div className="flex gap-2 mb-8 border-b" role="tablist">
          {['overview', 'detail', 'export'].map(tab => (
            <button
              key={tab}
              role="tab"
              aria-selected={activeTab === tab}
              onClick={() => setActiveTab(tab as any)}
              className={`px-4 py-2 text-label font-mono transition-colors ${
                activeTab === tab
                  ? 'text-accent border-b-2 border-accent'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              {tab.charAt(0).toUpperCase() + tab.slice(1)}
            </button>
          ))}
        </div>

        {activeTab === 'overview' && (
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            {/* Winner Card */}
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.1 }}
              className="card mb-8 ring-2 ring-green-500"
            >
              <div className="flex items-center justify-between mb-6">
                <div>
                  <span className="text-label text-accent mb-2 block">OVERALL WINNER</span>
                  <div className="flex items-center gap-3">
                    <span className="text-display font-mono text-accent">
                      {sampleVerdict.winner.toUpperCase()}
                    </span>
                    <span className="verification-chip verification-chip--supported">
                      <CheckCircle2 size={12} /> Best Overall
                    </span>
                  </div>
                </div>
                <div className="text-right">
                  <p className="text-sm text-muted-foreground">Runner-up</p>
                  <p className="text-h2 font-mono text-amber-600 dark:text-amber-400">
                    {sampleVerdict.runner_up?.toUpperCase()}
                  </p>
                </div>
              </div>
            </motion.div>

            {/* Strategy Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-12">
              {strategies.map(name => (
                <StrategyCard
                  key={name}
                  name={name}
                  data={sampleVerdict.metrics[name]}
                  isWinner={name === sampleVerdict.winner}
                  isRunnerUp={name === sampleVerdict.runner_up}
                />
              ))}
            </div>

            {/* Verification Summary */}
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.3 }}
              className="card mb-8"
            >
              <h3 className="text-h2 mb-6">Verification Summary (All Questions)</h3>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                {[
                  { label: 'Supported', value: '78%', color: 'green', icon: CheckCircle2 },
                  { label: 'Partial', value: '14%', color: 'amber', icon: AlertCircle },
                  { label: 'Unsupported', value: '6%', color: 'red', icon: XCircle },
                  { label: 'Not Found', value: '2%', color: 'gray', icon: AlertCircle },
                ].map(item => (
                  <div key={item.label} className="text-center p-6">
                    <item.icon className={`w-8 h-8 mx-auto mb-2 text-${item.color}-500`} />
                    <p className="text-h2 font-bold text-${item.color}-600 dark:text-${item.color}-400">{item.value}</p>
                    <p className="text-label text-muted-foreground mt-1">{item.label}</p>
                  </div>
                ))}
              </div>
            </motion.div>
          </div>
        )}

        {activeTab === 'detail' && (
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            <MetricComparison />
          </motion.div>
        )}

        {activeTab === 'export' && (
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="space-y-6"
          >
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5 }}
              className="card"
            >
              <h3 className="text-h2 mb-4">Export Verdict Data</h3>
              <p className="text-muted-foreground mb-6">
                Download the complete benchmark results for offline analysis or reporting.
              </p>
              <div className="flex flex-wrap gap-4">
                <button className="btn btn-primary">
                  <Download className="w-4 h-4 mr-2" />
                  Download JSON
                </button>
                <button className="btn btn-secondary">
                  <Download className="w-4 h-4 mr-2" />
                  Download CSV
                </button>
                <button className="btn btn-ghost">
                  <Download className="w-4 h-4 mr-2" />
                  Download Markdown
                </button>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.1 }}
              className="card"
            >
              <h3 className="text-h2 mb-4">Embed Verdict Badge</h3>
              <p className="text-muted-foreground mb-4">
                Add a dynamic verdict badge to your documentation or README.
              </p>
              <div className="terminal">
                <div className="terminal__header">
                  <span className="terminal__dot terminal__dot--close"></span>
                  <span className="terminal__dot terminal__dot--minimize"></span>
                  <span className="terminal__dot terminal__dot--maximize"></span>
                  <span className="flex-1 text-xs text-gray-400">badge.svg</span>
                </div>
                <div className="terminal__body">
                  <pre className="text-xs overflow-x-auto">
{`<svg xmlns="http://www.w3.org/2000/svg" width="120" height="20">
  <rect width="120" height="20" rx="3" fill="#F5F2EB"/>
  <text x="60" y="14" font-family="Geist Mono" font-size="11" fill="#1A1A1A" text-anchor="middle" font-weight="500">
    Winner: Hybrid (81% Green)
  </text>
</svg>`}
                  </pre>
                </div>
              </div>
            </motion.div>
          </div>
        )}

      </div>

      {/* Footer */}
      <footer className="border-t py-12 bg-gray-50 dark:bg-gray-900">
        <div className="container">
          <p className="text-sm text-muted-foreground text-center">
            Data from 80 frozen golden set questions · Span-verified citations · Not legal advice
          </p>
        </div>
      </footer>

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

export default ReportScreen;