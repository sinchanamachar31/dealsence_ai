import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import CampaignWorkspace from './CampaignWorkspace';
import {apiGet,apiPost} from '../api/client';
import {accountRequest} from '../community/accounts';

jest.mock('../context/SessionContext',()=>({useSession:()=>({session:{creatorId:99}})}));
jest.mock('../api/client',()=>({apiGet:jest.fn(),apiPost:jest.fn()}));
jest.mock('../community/accounts',()=>({accountRequest:jest.fn()}));

const show=()=>render(<MemoryRouter><CampaignWorkspace creator/></MemoryRouter>);

test('demo picker alone cannot load private work',async()=>{
  accountRequest.mockRejectedValue({status:401});
  show();
  expect(await screen.findByText('Sign in as creator')).toBeInTheDocument();
  expect(apiGet).not.toHaveBeenCalled();
});

test('only explicit creator action sends an acceptance, failed response stays visible',async()=>{
  accountRequest.mockResolvedValue({role:'creator',username:'fixture'});
  apiGet.mockResolvedValue({notifications:[],invitations:[{id:8,name:'Trial',status:'SENT',currency:'INR',
    campaign_status:'ACTIVE',tasks:[],deliverables:[],events:[],fee_minor:100}]});
  apiPost.mockRejectedValue(new Error('Invitation expired'));
  show();
  const button=await screen.findByText('Accept invitation');
  expect(apiGet).toHaveBeenCalledWith('/api/enterprise/campaigns/inbox');
  expect(apiPost).not.toHaveBeenCalled();
  fireEvent.click(button);
  await waitFor(()=>expect(apiPost).toHaveBeenCalledWith('/api/enterprise/campaigns/invitations/8/accept',{}));
  expect(await screen.findByText('Invitation expired')).toBeInTheDocument();
  expect(screen.queryByText(/Assignment #/)).not.toBeInTheDocument();
});
