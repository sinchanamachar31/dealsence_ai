import { useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import Modal from '@mui/material/Modal';
import { fetchContent, fetchCreatorProfile, fetchCreators } from '../api';
import Post from '../Post';
import { Navigation, Link, postPath, profilePath } from './navigation';
import { usePagedFeed, useRequest } from './browsing';
import { Avatar, Caption, CopyLink, Icon, Identity, Photo, Player, Tile, Timestamp, formatCount } from './media';
import { AccountPanel, SocialLinkApproval } from './accounts';
import { MonitoringPanel } from './monitoring';
import { ContentActions, FollowAction, NativeComments } from './socialActions';

export function Status({ title, text, retry }) {
  return <div className="community-status">
    <strong>{title}</strong>
    {text && <p>{text}</p>}
    {retry && <button className="community-secondary" type="button" onClick={retry}>Try again</button>}
  </div>;
}

function Loading({ label, skeleton = false }) {
  return <div className={skeleton ? 'community-skeleton' : 'community-status'} role="status">
    <span className={skeleton ? 'community-sr' : undefined}>{label}</span>
    {skeleton && <><span /><span /></>}
  </div>;
}

function PageEnd({ feed }) {
  if (feed.pending) return <Loading label="Loading posts…" skeleton={!feed.items.length} />;
  if (feed.error) return <Status title="Posts could not be loaded" retry={feed.load} />;
  if (!feed.items.length) return <Status title="No posts to show" />;
  if (feed.hasMore) return <button className="community-secondary community-page-more" type="button" onClick={feed.load}>Load more posts</button>;
  return <p className="community-feed-end">You’re caught up.</p>;
}

function Discovery({ spotlight }) {
  return <section className="community-discovery" aria-labelledby="discovery-title">
    <div className="community-section-heading"><h2 id="discovery-title">Discover creators</h2><Link to="/explore">Explore</Link></div>
    {spotlight.pending && <Loading label="Loading featured creators…" />}
    {spotlight.error && <Status title="Featured creators are unavailable" retry={spotlight.retry} />}
    {!spotlight.pending && !spotlight.error && !spotlight.data?.length && <Status title="No featured creators" />}
    <div className="community-discovery-scroll">
      {spotlight.data?.map((creator) => <Link key={creator.id} to={profilePath(creator.handle)} title={creator.handle}
        aria-label={creator.display_name + ' ' + creator.handle}>
        <Avatar creator={creator} size={58} ring />
        <span>{creator.display_name.split(' ')[0]}</span>
      </Link>)}
    </div>
  </section>;
}

function Suggestions({ roster, spotlight }) {
  const featured = new Set((spotlight.data || []).map((creator) => creator.id));
  const used = new Set();
  const suggestions = (roster.data || []).filter((creator) => {
    if (creator.is_demo_creator || featured.has(creator.id) || used.has(creator.niche)) return false;
    used.add(creator.niche);
    return true;
  }).slice(0, 5);
  return <aside className="community-suggestions" aria-label="Suggested creators">
    <div className="community-section-heading"><h2>Suggested creators</h2><Link to="/profile">See all</Link></div>
    {roster.pending && <Loading label="Loading creators…" />}
    {roster.error && <Status title="Creators are unavailable" retry={roster.retry} />}
    {!roster.pending && !roster.error && !suggestions.length && <Status title="No suggestions available" />}
    <ul>{suggestions.map((creator) => <li key={creator.id}><Identity creator={creator} niche />
      <Link to={profilePath(creator.handle)} aria-label={'View ' + creator.display_name}>View</Link></li>)}</ul>
    <p className="community-simulation-note">A simulated community with fictional creators.</p>
  </aside>;
}

export function Home({ roster, spotlight }) {
  const feed = usePagedFeed();
  return <div className="community-home">
    <section aria-labelledby="home-title" className="community-home-feed">
      <header className="community-page-header"><h1 id="home-title">Home</h1></header>
      <Discovery spotlight={spotlight} />
      <div className="community-feed" aria-label="Home feed">
        {feed.items.map((item, index) => <Post key={item.id} item={item} eager={index === 0} />)}
      </div>
      <PageEnd feed={feed} />
    </section>
    <Suggestions roster={roster} spotlight={spotlight} />
  </div>;
}

function CreatorList({ items }) {
  return <ul className="community-creator-list">
    {items.map((creator) => <li key={creator.id}>
      <Link to={profilePath(creator.handle)} className="community-list-row">
        <Avatar creator={creator} />
        <span><strong>{creator.display_name}</strong><small>{creator.handle} · {creator.niche}</small></span>
        <Icon name="right" size={18} />
      </Link>
    </li>)}
  </ul>;
}

export function Search() {
  const [query, setQuery] = useState('');
  const search = query.trim();
  const load = useCallback(async (signal) => {
    if (!search) return [];
    const matches = await fetchCreators(search.replace(/^@/, ''), signal);
    const handle = search.replace(/^@/, '');
    if ((!search.startsWith('@') && matches.length) || !/^[a-z\d._]{1,30}$/i.test(handle) || matches.some((creator) => creator.handle.toLowerCase() === '@' + handle.toLowerCase())) {
      return matches.filter((creator) => creator.is_active !== false);
    }
    try {
      const alias = await fetchCreatorProfile(handle, signal);
      if (alias.is_active === false || matches.some((creator) => creator.id === alias.id)) return matches;
      return [alias, ...matches];
    } catch (error) {
      if (error.status === 404) return matches.filter((creator) => creator.is_active !== false);
      throw error;
    }
  }, [search]);
  const request = useRequest(load, 250);
  return <section className="community-narrow">
    <header className="community-page-header"><h1>Search</h1></header>
    <label htmlFor="creator-search" className="community-sr">Find creators</label>
    <div className="community-search-field"><Icon name="search" size={19} />
      <input id="creator-search" type="search" value={query} placeholder="Name, username or niche"
        onChange={(event) => setQuery(event.target.value)} />
      {query && <button type="button" className="community-icon-button" aria-label="Clear search" onClick={() => setQuery('')}><Icon name="close" size={17} /></button>}
    </div>
    {!search ? <Status title="Find a creator" text="Search by name, username or niche." />
      : request.pending ? <Loading label="Searching…" />
        : request.error ? <Status title="Search is unavailable" retry={request.retry} />
          : request.data?.length ? <CreatorList items={request.data} /> : <Status title="No creators found" />}
  </section>;
}

export function GuestProfile({ roster, legacy = false }) {
  return <section className="community-narrow">
    <header className="community-page-header"><h1>Creator directory</h1>
      <p>Choose a creator to view their public profile.</p>
    </header>
    <AccountPanel platform="social" />
    {legacy && <SocialLinkApproval />}
    <MonitoringPanel platform="social" />
    {roster.pending ? <Loading label="Loading creators…" /> : roster.error
      ? <Status title="Creator directory is unavailable" retry={roster.retry} />
      : <CreatorList items={roster.data || []} />}
  </section>;
}

export function Explore({ roster }) {
  const [niche, setNiche] = useState('');
  const options = useMemo(() => [...new Set((roster.data || [])
    .map((creator) => creator.niche).filter(Boolean))].sort(), [roster.data]);
  const feed = usePagedFeed({ niche, discoveryNiches: options, enabled: !roster.pending });
  return <section className="community-wide">
    <header className="community-page-header community-explore-heading"><h1>Explore</h1>
      <label>Category <select value={niche} onChange={(event) => setNiche(event.target.value)}>
        <option value="">All categories</option>{options.map((value) => <option key={value}>{value}</option>)}
      </select></label>
    </header>
    <div className="community-grid" aria-label="Explore posts">
      {feed.items.map((item) => <Tile key={item.id} item={item} />)}
    </div>
    <PageEnd feed={feed} />
  </section>;
}

export function CreatorProfile({ handle }) {
  const { go, location } = useContext(Navigation);
  const cache = useRef(null);
  const load = useCallback(async (signal) => {
    if (cache.current?.canonicalHandle === handle) return cache.current.creator;
    const creator = await fetchCreatorProfile(handle, signal);
    if (!signal.aborted) cache.current = { requested: handle, canonicalHandle: creator.handle.replace(/^@/, ''), creator };
    return creator;
  }, [handle]);
  const request = useRequest(load);
  const [selection, setSelection] = useState({ id: null, tab: 'posts' });
  const cached = cache.current;
  const creator = cached && (cached.requested === handle || cached.canonicalHandle === handle) ? cached.creator : null;
  const tab = selection.id === creator?.id ? selection.tab : 'posts';
  const canonical = creator?.handle && profilePath(creator.handle);
  useEffect(() => {
    if (canonical && location.pathname.startsWith('/creator/') && location.pathname !== canonical) {
      go(canonical, { replace: true });
    }
  }, [canonical, go, location.pathname]);
  if (request.pending && !creator) return <Loading label="Loading profile…" skeleton />;
  if (request.error || !creator || creator.is_active === false) {
    const missing = request.error?.status === 404 || creator?.is_active === false;
    return <Status title={missing ? 'Creator not found' : 'Profile could not be loaded'} retry={missing ? undefined : request.retry} />;
  }
  const items = creator.contents || [];
  const visible = tab === 'reels' ? items.filter((item) => item.video_path && item.media_type === 'reel') : items;
  return <section className="community-profile community-wide">
    <header className="community-profile-header">
      <Avatar creator={creator} size={132} ring={creator.spotlight_order != null} />
      <div>
        <h1>{creator.handle}</h1>
        <div className="community-profile-stats">
          <span><strong>{formatCount(items.length)}</strong> posts</span>
          {Number.isFinite(creator.follower_count) && <span><strong>{formatCount(creator.follower_count)}</strong> followers</span>}
          {Number.isFinite(creator.following_count) && <span><strong>{formatCount(creator.following_count)}</strong> following</span>}
          {Number.isFinite(creator.engagement_rate) && <span><strong>{creator.engagement_rate}%</strong> engagement</span>}
        </div>
        <strong className="community-display-name">{creator.display_name}</strong>
        {creator.bio && <p className="community-bio">{creator.bio}</p>}
        {creator.niche && <p className="community-niche">{creator.niche}</p>}
        <div className="community-profile-actions">
          <FollowAction creatorId={creator.id} />
          <Link className="community-business-link" to={'/ai/performance/' + encodeURIComponent('ig_sim_' + creator.id)}>
            <Icon name="spark" size={16} /> Business intelligence
          </Link>
        </div>
      </div>
    </header>
    <div className="community-profile-tabs" aria-label="Creator media">
      {['posts', 'reels'].map((view) => <button key={view} type="button" aria-pressed={tab === view}
        className={tab === view ? 'current' : ''} onClick={() => setSelection({ id: creator.id, tab: view })}>
        <Icon name={view === 'posts' ? 'explore' : 'reels'} size={17} />{view === 'posts' ? 'Posts' : 'Reels'}
      </button>)}
    </div>
    <div className="community-grid">{visible.map((item) => <Tile key={item.id} item={{ ...item, creator }} />)}</div>
    {!visible.length && <Status title={tab === 'reels' ? 'No reels yet' : 'No posts yet'} />}
  </section>;
}

export function PostViewer({ slug, overlay }) {
  const { go } = useContext(Navigation);
  const load = useCallback((signal) => fetchContent(slug, signal), [slug]);
  const request = useRequest(load);
  const item = request.data;
  const close = useCallback(() => {
    if (overlay) window.history.back();
    else go('/');
  }, [overlay, go]);
  const content = <section className="community-detail" aria-labelledby="post-detail-title">
    <header className="community-detail-header">
      <h2 id="post-detail-title">Post</h2>
      <button className="community-icon-button" type="button" onClick={close} aria-label={overlay ? 'Close post' : 'Back to home'}><Icon name={overlay ? 'close' : 'left'} /></button>
    </header>
    {request.pending ? <Loading label="Loading post…" /> : request.error ? <Status
      title={request.error.status === 404 ? 'Post not found' : 'Post could not be loaded'}
      retry={request.error.status === 404 ? undefined : request.retry} /> : item && <>
      <div className="community-detail-media">
        {item.video_path ? <Player key={item.id} item={item} /> : <Photo item={item} eager />}
      </div>
      <div className="community-detail-info">
        <Identity creator={item.creator} niche />
        {item.caption && <p className="community-caption"><Caption text={item.caption} /></p>}
        <div className="community-counts"><span>{formatCount(item.likes)} likes</span><span>{formatCount(item.views)} views</span></div>
        <div className="community-post-actions"><ContentActions item={item}><CopyLink item={item} /></ContentActions></div>
        <Timestamp value={item.posted_at} />
        <h3 id="post-comments-title">Comments <small>{formatCount(item.comments_count)}</small></h3>
        {item.comments.length ? <ol className="community-comment-list" aria-labelledby="post-comments-title">
          {item.comments.map((comment) => <li key={comment.id} data-comment-id={comment.id}>
            <Avatar creator={{ display_name: comment.author_handle }} size={32} />
            <div><strong>{comment.author_handle}</strong><p>{comment.text}</p><Timestamp value={comment.created_at} /></div>
          </li>)}
        </ol> : <p className="community-muted">No historical comments.</p>}
        <NativeComments key={item.id} item={item} />
      </div>
    </>}
  </section>;
  if (!overlay) return <div className="community-detail-page">{content}</div>;
  return <Modal open onClose={close} disableRestoreFocus aria-labelledby="post-detail-title"
    className="community-modal">
    <div className="community-modal-window" role="dialog" aria-modal="true" aria-labelledby="post-detail-title" tabIndex={-1}>
      {content}
    </div>
  </Modal>;
}

export function Reels({ slug }) {
  const { go, location } = useContext(Navigation);
  const feed = usePagedFeed({ videos: true });
  const load = useCallback((signal) => slug ? fetchContent(slug, signal) : Promise.resolve(null), [slug]);
  const byIndex = feed.items.findIndex((item) => item.content_slug === slug);
  const direct = useRequest(load);
  const index = slug ? byIndex : 0;
  const item = slug ? feed.items[index] || direct.data : feed.items[0];
  const advance = useRef(false);
  const previous = index > 0 ? feed.items[index - 1] : null;
  const next = feed.items[index + 1];
  useEffect(() => {
    if (advance.current && next) {
      advance.current = false;
      go('/reels/' + encodeURIComponent(next.content_slug));
    }
  }, [go, next]);
  function move(direction) {
    const adjacent = direction < 0 ? previous : next;
    if (adjacent) go('/reels/' + encodeURIComponent(adjacent.content_slug));
    else if (direction > 0 && feed.hasMore) {
      advance.current = true;
      feed.load();
    }
  }
  if (!item) {
    if (feed.pending || (slug && direct.pending)) return <Loading label="Loading reels…" />;
    return <Status title={slug ? 'Reel not found' : 'No reels available'}
      retry={feed.error ? feed.load : undefined} />;
  }
  if (!item.video_path) return <Status title="This post is a photo" text="Open it from Explore to see the full post." />;
  return <section className="community-reels" tabIndex={0} aria-labelledby="reels-title" onKeyDown={(event) => {
    if (event.target.tagName === 'INPUT') return;
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault();
      move(event.key === 'ArrowUp' ? -1 : 1);
    }
  }}>
    <header className="community-page-header community-reels-heading">
      <h1 id="reels-title">Reels</h1>
      <div className="community-reel-nav" role="group" aria-label="Reel navigation">
        <button type="button" className="community-secondary" onClick={() => move(-1)}
          aria-label="Previous reel" disabled={!previous}><Icon name="up" size={19} /></button>
        <button type="button" className="community-secondary" onClick={() => move(1)}
          aria-label="Next reel" disabled={!next && (!feed.hasMore || feed.pending)}><Icon name="down" size={19} /></button>
      </div>
    </header>
    <article className="community-reel">
      <Player key={item.id} item={item} inactive={Boolean(location.state?.under)} />
      <div className="community-reel-info">
        <Identity creator={item.creator} />
        {item.caption && <p className="community-caption"><Caption text={item.caption} /></p>}
      </div>
      <div className="community-reel-engagement" role="group" aria-label="Reel engagement">
        <ContentActions item={item} reel>
          <Link to={postPath(item.content_slug)} overlay aria-label={'Open comments (' + formatCount(item.comments_count) + ')'}>
            <span className="community-reel-action"><Icon name="comment" /></span><span>{formatCount(item.comments_count)}</span>
          </Link>
        </ContentActions>
      </div>
    </article>
    {feed.error && <Status title="More reels could not be loaded" retry={feed.load} />}
  </section>;
}
