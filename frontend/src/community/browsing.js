import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchFeedPage } from '../api';

export function mergePages(current, incoming) {
  const seen = new Set(current.map((item) => item.id));
  return current.concat(incoming.filter((item) => {
    if (seen.has(item.id)) return false;
    seen.add(item.id);
    return true;
  }));
}

const startCursor = { offset: 0, throughId: null, hasMore: true };
const initialFeed = { items: [], pending: true, hasMore: true, error: '' };

function interleave(pages) {
  const length = Math.max(...pages.map((page) => page.items.length));
  return Array.from({ length }, (_, index) => pages.flatMap(({ items }) =>
    index < items.length ? [items[index]] : [])).flat();
}

function orderDiscoveryBatch(current, items) {
  const shown = new Set(current.map((item) => item.thumbnail_path).filter(Boolean));
  const fresh = [];
  const repeated = [];
  for (const item of items) {
    const thumbnail = item.thumbnail_path;
    if (thumbnail && shown.has(thumbnail)) {
      repeated.push(item);
    } else {
      if (thumbnail) shown.add(thumbnail);
      fresh.push(item);
    }
  }
  return current.concat(fresh, repeated);
}

export function usePagedFeed({ niche = '', videos = false, discoveryNiches, enabled = true } = {}) {
  const [state, setState] = useState(initialFeed);
  const request = useRef(null);
  const cursors = useRef(new Map());
  const sources = useMemo(() => (
    !niche && discoveryNiches?.length ? discoveryNiches : [niche]
  ), [discoveryNiches, niche]);
  const load = useCallback(async () => {
    const active = sources.filter((source) => cursors.current.get(source)?.hasMore);
    if (!enabled || request.current || !active.length) return;
    const controller = new AbortController();
    request.current = controller;
    setState((prev) => ({ ...prev, pending: true, error: '' }));
    try {
      const limit = Math.ceil(12 / sources.length);
      const pages = await Promise.all(active.map((source) => fetchFeedPage({
        ...cursors.current.get(source), niche: source, videos, limit, signal: controller.signal,
      })));
      if (controller.signal.aborted) return;
      active.forEach((source, index) => {
        const page = pages[index];
        const { offset } = cursors.current.get(source);
        cursors.current.set(source, {
          offset: page.next_offset ?? offset + page.items.length,
          throughId: page.through_id,
          hasMore: page.has_more,
        });
      });
      const hasMore = [...cursors.current.values()].some((cursor) => cursor.hasMore);
      setState((prev) => {
        const merged = mergePages(prev.items, interleave(pages));
        const items = !niche && discoveryNiches?.length
          ? orderDiscoveryBatch(prev.items, merged.slice(prev.items.length)) : merged;
        return { items, pending: false, hasMore, error: '' };
      });
    } catch (error) {
      if (!controller.signal.aborted) {
        controller.abort();
        setState((prev) => ({ ...prev, pending: false, error: error.message }));
      }
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, [discoveryNiches, enabled, niche, sources, videos]);
  useEffect(() => {
    cursors.current = new Map(sources.map((source) => [source, startCursor]));
    setState(initialFeed);
    load();
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, [load, sources]);
  return { ...state, load };
}

export function useRequest(loader, delay = 0, enabled = true) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState({ pending: true, data: null, error: null });
  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    setState({ pending: true, data: null, error: null });
    const timer = setTimeout(async () => {
      try {
        const data = await loader(controller.signal);
        if (!controller.signal.aborted) setState({ pending: false, data, error: null });
      } catch (error) {
        if (!controller.signal.aborted) setState({ pending: false, data: null, error });
      }
    }, delay);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [loader, delay, enabled, revision]);
  return { ...state, retry: () => setRevision((value) => value + 1) };
}
