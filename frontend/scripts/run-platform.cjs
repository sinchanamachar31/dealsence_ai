const [platform, action] = process.argv.slice(2);
if (!['social', 'core'].includes(platform) || !['start', 'build'].includes(action)) {
  throw new Error('Choose social or core, followed by start or build.');
}
process.env.REACT_APP_PLATFORM = platform;
process.env.REACT_APP_API_URL ||= 'http://localhost:8000';
if (action === 'start') {
  process.env.HOST = '127.0.0.1';
  process.env.PORT = platform === 'social' ? '3000' : '3001';
} else {
  process.env.BUILD_PATH ||= platform === 'social' ? 'build/instagram' : 'build/dealsense';
}
require('react-scripts/scripts/' + action);
