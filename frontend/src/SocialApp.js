import { AccountProvider } from './community/accounts';
import CommunityApp from './CommunityApp';
import SocialAuthorizationPage from './SocialAuthorizationPage';

export default function SocialApp() {
  if (window.location.pathname === '/oauth/authorize') {
    return <AccountProvider><SocialAuthorizationPage /></AccountProvider>;
  }
  return <CommunityApp dealSenseUrl="http://localhost:3001" socialName="Instagram" />;
}
