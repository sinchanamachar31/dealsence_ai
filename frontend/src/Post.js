import { Link, postPath } from './community/navigation';
import { Caption, CopyLink, formatCount, Icon, Identity, Photo, Timestamp } from './community/media';

export default function Post({ item, eager }) {
  const target = postPath(item.content_slug);
  return <article className="community-post" data-content-id={item.id}>
    <header className="community-post-header"><Identity creator={item.creator} niche /><Timestamp value={item.posted_at} /></header>
    <Link to={target} overlay className="community-post-media"
      aria-label={'Open ' + (item.video_path ? 'video' : 'photo') + ' by ' + item.creator.handle}>
      <Photo item={item} eager={eager} />
      {item.video_path && <span className="community-tile-tag"><Icon name="play" size={19} /></span>}
    </Link>
    <div className="community-post-body">
      <div className="community-post-actions">
        <button type="button" disabled className="community-icon-button" aria-label="Likes unavailable"><Icon name="heart" /></button>
        <Link to={target} overlay className="community-icon-button" aria-label="Open comments"><Icon name="comment" /></Link>
        <CopyLink item={item} />
        <button type="button" disabled className="community-icon-button community-save" aria-label="Saving unavailable"><Icon name="bookmark" /></button>
      </div>
      <div className="community-counts"><strong>{formatCount(item.likes)} likes</strong>{item.video_path && <span>{formatCount(item.views)} views</span>}</div>
      {item.caption && <p className="community-caption"><Caption text={item.caption} /></p>}
      <Link className="community-comment-link" to={target} overlay>
        {item.comments_count ? 'View comments (' + formatCount(item.comments_count) + ')' : 'View post'}
      </Link>
    </div>
  </article>;
}
