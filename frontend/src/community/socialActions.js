
import { useState } from 'react';
import { useAccountResource, useAccounts } from './accounts';
import { formatCount, Icon, Timestamp } from './media';
import { Link } from './navigation';

function useActionState(path, includeComments = false) {
  const { available, sessions, request } = useAccounts();
  const { data, reload, error: readError } = useAccountResource(includeComments ? path + '?include_comments=true' : path);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function send(path, options) {
    setPending(true);
    setError('');
    try {
      await request('social', path, options);
      reload();
      return true;
    } catch (failure) {
      setError(failure.message);
      return false;
    } finally {
      setPending(false);
    }
  }
  return { available, signedIn: ['creator', 'audience'].includes(sessions.social?.role),
    data, pending, error: error || readError, send };
}

export function ContentActions({ item, reel = false, children }) {
  const path = '/api/community/content/' + item.id;
  const state = useActionState(path);
  const { available, signedIn, data, pending, error, send } = state;
  const control = (kind, flag, icon, on, off) => {
    const pressed = Boolean(data?.[flag]);
    const label = pressed ? off : on;
    const reelLikes = reel && kind === 'like'
      ? formatCount((Number(item.likes) || 0) + (data?.observed_likes || 0)) : null;
    const labelText = reelLikes === null ? null : <span>{reelLikes}</span>;
    const disabledLabel = reelLikes === null ? 'Likes unavailable' : reelLikes + ' likes. Liking unavailable';
    const contents = <><span className={reel ? 'community-reel-action' : undefined}><Icon name={icon} /></span>{labelText}</>;
    const className = reel ? undefined : 'community-icon-button' + (kind === 'save' ? ' community-save' : '');
    if (available && !signedIn) return <Link to="/profile" className={className} aria-label={'Sign in to ' + on.toLowerCase()}>{contents}</Link>;
    return <button type="button" className={className} disabled={!available || !data || pending}
      aria-label={available ? label : (kind === 'like' ? disabledLabel : 'Saving unavailable')}
      aria-pressed={pressed} onClick={() => send(path + '/' + kind, { method: 'PUT', body: { active: !pressed } })}>
      {contents}
    </button>;
  };
  return <>
    {control('like', 'liked', 'heart', 'Like', 'Unlike')}
    {children}
    {control('save', 'saved', 'bookmark', 'Save', 'Unsave')}
    {available && Boolean(data?.observed_likes) && <small aria-label="New likes">+{formatCount(data.observed_likes)} new likes</small>}
    {error && <small role="alert">{error}</small>}
  </>;
}

export function FollowAction({ creatorId }) {
  const path = '/api/community/creators/' + creatorId;
  const { available, signedIn, data, error, pending, send } = useActionState(path);
  if (available && !signedIn) return <Link to="/profile" className="community-secondary">Sign in to follow</Link>;
  return <>
    <button type="button" className="community-secondary" disabled={!available || !data || pending}
      aria-pressed={Boolean(data?.followed)}
      onClick={() => send(path + '/follow', { method: 'PUT', body: { active: !data.followed } })}>
      {data?.followed ? 'Unfollow' : 'Follow'}
    </button>
    {Boolean(data?.observed_followers) && <small>+{formatCount(data.observed_followers)} new followers</small>}
    {error && <small role="alert">{error}</small>}
  </>;
}

export function NativeComments({ item }) {
  const path = '/api/community/content/' + item.id;
  const { available, signedIn, data, error, pending, send } = useActionState(path, true);
  const [edit, setEdit] = useState(null);
  const [parent, setParent] = useState(null);
  const [text, setText] = useState('');
  if (!available) return null;

  async function submit(event) {
    event.preventDefault();
    const done = await send(path + '/comments' + (edit ? '/' + edit : ''), {
      method: edit ? 'PATCH' : 'POST', body: { text, ...(edit ? {} : { parent_id: parent }) },
    });
    if (done) {
      setText('');
      setEdit(null);
      setParent(null);
    }
  }

  function entry(comment) {
    return <li key={comment.id} data-native-comment={comment.id}>
      <strong>{comment.author_handle}</strong> <Timestamp value={comment.created_at} />
      <p>{comment.deleted ? 'Comment deleted' : comment.text}</p>
      {!comment.deleted && signedIn && <div className="community-account-actions">
        {!comment.parent_id && <button type="button" className="community-secondary"
          onClick={() => { setEdit(null); setParent(comment.id); setText(''); }}>Reply</button>}
        {comment.owned && <>
          <button type="button" className="community-secondary"
            onClick={() => { setEdit(comment.id); setParent(null); setText(comment.text); }}>Edit</button>
          <button type="button" className="community-secondary" disabled={pending} onClick={async () => {
            if (await send(path + '/comments/' + comment.id, { method: 'DELETE' }) && edit === comment.id) {
              setEdit(null);
              setText('');
            }
          }}>Delete</button>
        </>}
      </div>}
      {!comment.parent_id && <ol className="community-native-replies">
        {data.comments.filter((reply) => reply.parent_id === comment.id).map(entry)}
      </ol>}
    </li>;
  }

  return <section className="community-native-comments" aria-label="Community comments">
    <h3>Community comments {data ? '(' + data.observed_comments + ')' : ''}</h3>
    {!!data?.comments.length && <ol className="community-native-thread">
      {data.comments.filter((comment) => !comment.parent_id).map(entry)}
    </ol>}
    {signedIn ? <form onSubmit={submit}>
      <label>{edit ? 'Edit comment' : parent ? 'Reply' : 'Add a comment'}
        <textarea value={text} onChange={(event) => setText(event.target.value)} maxLength={2000} required />
      </label>
      <div className="community-account-actions">
        <button className="community-secondary" disabled={pending || !text.trim()}>
          {edit ? 'Save comment' : parent ? 'Post reply' : 'Post comment'}
        </button>
        {(edit || parent) && <button type="button" className="community-secondary"
          onClick={() => { setText(''); setEdit(null); setParent(null); }}>Cancel</button>}
      </div>
    </form> : <Link to="/profile">Sign in to comment</Link>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
