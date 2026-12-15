import SavedStudio from './SavedStudio';
import {useSession} from '../../context/SessionContext';
import {Button} from '@mui/material';
import React, { useEffect, useState } from 'react';
import DealSenseWorkspace from '../../components/dealsense/DealSenseWorkspace';
import { apiGet } from '../../api/client';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import { PageIntro } from '../../components/PremiumUI';

export default function StudioPage() {
  const {session}=useSession();
  const [explore,setExplore]=useState(false);
  if(session?.role!=='enterprise') return <Discovery/>;
  return <>
    <Button variant="outlined" onClick={()=>setExplore(x=>!x)}>{explore?'Back to saved promotions':'Explore an independent sample brief'}</Button>
    {explore?<Discovery/>:<SavedStudio key={session.enterpriseId}/>}
  </>;
}

function Discovery() {
  const [creators, setCreators] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    apiGet('/api/sim/creators?limit=200')
      .then((rows) => {
        if (active) setCreators(rows);
      })
      .catch((failure) => {
        if (active) setError(failure.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  return (
    <>
      <PageIntro
        eyebrow="AI Match Studio"
        title="Explainable creator matching"
        description="Build a campaign brief and inspect the evidence behind each recommendation."
      />
      <ErrorBanner error={error} />
      {loading ? <LoadingSkeleton rows={6} /> : <DealSenseWorkspace creators={creators} />}
    </>
  );
}
