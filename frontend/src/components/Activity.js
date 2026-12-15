import {MetricCard} from './PremiumUI';

const key='dealsense.recommendationResponses';
export function recordActivity(count=1) {
  try {
    sessionStorage.setItem(key,String(Number(sessionStorage.getItem(key))+count));
  } catch { /* Storage can be disabled. */ }
}

export default function Activity(){
  let count=null;
  try {count=Number(sessionStorage.getItem(key));} catch { /* Unavailable */ }
  return <MetricCard label="AI responses" value={count} detail="Successful recommendation requests in this tab" accent="cyan"/>;
}
