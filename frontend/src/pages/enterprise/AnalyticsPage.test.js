import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import AnalyticsPage from './AnalyticsPage';
import {apiGet} from '../../api/client';

jest.mock('../../context/SessionContext',()=>({useSession:()=>({session:{enterpriseId:7,entityName:'Local'}})}));
jest.mock('../../api/client',()=>({apiGet:jest.fn(),API_BASE_URL:'http://localhost:8000'}));

function show(path){
  render(<MemoryRouter initialEntries={[path]}><AnalyticsPage/></MemoryRouter>);
}
const fixture={enterprise:{id:7,company_name:'Local'},generated:'2026-12-15T12:00:00Z',
  options:{promotions:[{id:9,product_name:'Product'}],campaigns:[],creators:[]},
  promotions:[],metrics:{promotions:0},notes:[],demand:[],insights:[],financials:[]};

test('empty data and exports stay scoped to the current selection',async()=>{
  apiGet.mockResolvedValue(fixture);
  show('/enterprise/analytics?promotion=9');
  expect(await screen.findByText('No authorized demand data available')).toBeInTheDocument();
  expect(screen.getByText('Download CSV').closest('a')).toHaveAttribute('href',
    'http://localhost:8000/api/enterprise/analytics/reports/overview?enterprise_id=7&promotion=9');
  fireEvent.click(screen.getByText('Reset filters'));
  await waitFor(()=>expect(apiGet).toHaveBeenCalledWith('/api/enterprise/analytics?enterprise_id=7',{quiet:true}));
});
test('creator comparison preserves original rank and exports selected result IDs',async()=>{
  apiGet.mockResolvedValue({...fixture,runs:[{id:4,promotion_id:9,brief_version:1}],candidates:[
    {id:33,rank:82,run_id:4,handle:'@demo',match_score:33.3,components:{engagement:20},sim_creator_id:121,assignment_eligible:1,engagement_rate:0}]});
  show('/enterprise/analytics?tab=creators');
  fireEvent.click(await screen.findByLabelText('Select @demo · R4'));
  expect(screen.getByText('Side-by-side evidence')).toBeInTheDocument();
  expect(screen.getAllByText('82').length).toBeGreaterThan(1);
  expect(screen.getByText('Download CSV').closest('a').href).toContain('selection=33');
});
test('failed access shows no data or report link',async()=>{
  apiGet.mockRejectedValue(new Error('Enterprise access denied.'));
  show('/enterprise/analytics');
  expect(await screen.findByText('Enterprise access denied.')).toBeInTheDocument();
  expect(screen.queryByText('Download CSV')).toBeNull();
});
