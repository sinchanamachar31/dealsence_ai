import {render,screen,fireEvent} from '@testing-library/react';
import DemandPage from './DemandPage';
import {apiGet,apiPost} from '../../api/client';

jest.mock('../../context/SessionContext',()=>({useSession:()=>({session:{enterpriseId:7}})}));
jest.mock('../../api/client',()=>({apiGet:jest.fn(),apiPost:jest.fn()}));

test('scoped empty state is read-only and cannot imply a trend or sales',async()=>{
  apiGet.mockImplementation(async path=>{
    if(path.endsWith('?enterprise_id=7'))return [{id:20,brief_version:2,product_name:'Fixture'}];
    if(path.endsWith('availability?version=2'))return [{source:'project',candidates:42,available:0,releases:0,excluded:42}];
    return [];
  });
  render(<DemandPage/>);
  expect(await screen.findByText('No authorized audience evidence is currently available for this analysis.')).toBeInTheDocument();
  expect(screen.getByText(/42 candidate records/)).toBeInTheDocument();
  expect(screen.queryByText(/trend|revenue|ROI/i)).not.toBeInTheDocument();
  expect(apiPost).not.toHaveBeenCalled();
});

test('opening a saved snapshot plots returned counts without another classification',async()=>{
  const run={id:37,requested_source:'project',actual_source:'project',status:'completed',authorized_count:8,
    candidate_count:9,excluded_count:1,config:{minimum:3},started_at:'2026-01-01T00:00:00Z',completed_at:'2026-01-01T00:01:00Z'};
  apiGet.mockImplementation(async path=>{
    if(path.endsWith('?enterprise_id=7'))return [{id:20,brief_version:2,product_name:'Fixture'}];
    if(path.includes('availability'))return [{source:'project',candidates:9,available:8,releases:8,excluded:1}];
    if(path.endsWith('/summary'))return {run,summary:{category:'Food',eligible:8,relevant:7,indicator:24.25,
      confidence:.3,coverage:1,uncertainty:.7,counts:{price:7},secondary_counts:{},
      metrics:{uncertain:0,spam:0,duplicates:0,category:7,product:0,confidence_bands:{moderate:8}}}};
    if(path.includes('/creators'))return [];
    return [run];
  });
  render(<DemandPage/>);
  fireEvent.click(await screen.findByText('Open snapshot'));
  expect(await screen.findByText('price · 7')).toBeInTheDocument();
  expect(screen.queryByText('Compare snapshots')).not.toBeInTheDocument();
  expect(apiPost).not.toHaveBeenCalled();
});
