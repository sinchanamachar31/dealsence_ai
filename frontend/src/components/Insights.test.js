import {fireEvent, render, screen} from '@testing-library/react';
import {Products} from './Comparisons';
import ContentInsights from './ContentInsights';
import {Autopsy} from './MatchInsights';

test('compares stable IDs across ranking changes and excludes missing rows from shared results',()=>{
  const item={influencer_id:'one',instagram_handle:'@one',rank:2,match_score:60};
  const result={
    left:{product:'A',recommendations:[{...item,influencer_id:'two',instagram_handle:'@two',rank:1},item]},
    right:{product:'B',recommendations:[{...item,rank:1,match_score:75}]}
  };
  render(<Products result={result}/>);
  expect(screen.getByText(/@one · A #2 → B #1 · Match Δ 15.00/)).toBeInTheDocument();
  expect(screen.getByText(/@two · A #1 → B outside shortlist/)).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText('Shared creators only'));
  expect(screen.queryByText(/@two/)).not.toBeInTheDocument();
});

test('content drilldown preserves observed zeroes and distinguishes missing reach',async()=>{
  render(<ContentInsights creator={{display_name:'Creator',contents:[{
    id:1,caption:'Demo reel',media_type:'reel',category:'Review',views:100,likes:0,comments_count:2
  }]}}/>);
  fireEvent.click(screen.getByText('reel #1 · 100'));
  expect(await screen.findByRole('dialog')).toHaveTextContent('Likes 0 · Comments 2');
  expect(screen.getByRole('dialog')).toHaveTextContent('Unique reach Unavailable');
});

test('autopsy uses returned contributions even when the current form has changed',()=>{
  render(<Autopsy item={{match_score:84,niche_score:80,match_autopsy:{weighted_contributions:{niche_contribution:20}}}}/>);
  expect(screen.getByText(/niche · 20 pts/)).toBeInTheDocument();
  expect(screen.getByText(/Effective weight ≈ 25.0%/)).toBeInTheDocument();
});
