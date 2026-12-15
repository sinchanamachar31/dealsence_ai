import useApiData from '../hooks/useApiData';
import LoadingSkeleton from './LoadingSkeleton';
import ErrorBanner from './ErrorBanner';
import {InsightCard} from './PremiumUI';
import Lens from './Lens';

export default function RuntimePage({page:Page, audience:Alternative}) {
  const {data,loading,error,retry}=useApiData('/health');
  if (loading) return <LoadingSkeleton rows={3}/>;
  if (error) return <ErrorBanner error={error} onRetry={retry}/>;
  const restricted=!!(data?.audience_runtime || data?.read_only);
  if(restricted && Alternative) return <Alternative/>;
  return <Page restricted={restricted} runtime={data}/>;
}

export function BenchmarkPage() {
  const {data,loading,error,retry}=useApiData('/api/instagram/studio/status');
  if(loading) return <LoadingSkeleton rows={3}/>;
  if(error) return <ErrorBanner error={error} onRetry={retry}/>;
  const evaluation=data?.evaluation;
  return <InsightCard title="Model evaluation" subtitle="Stored benchmark results. Live feedback evaluation is unavailable in this mode.">
    {evaluation && <p>{evaluation.creator_count} profiles · {evaluation.source}</p>}
    <Lens title="Retrieval quality" data={Object.entries(evaluation?.metrics || {}).map(([label,x])=>({label,...x}))}
      series={{mrr:'Mean reciprocal rank',ndcg:'NDCG',p5:'Precision @ 5',r10:'Recall @ 10'}}/>
  </InsightCard>;
}
