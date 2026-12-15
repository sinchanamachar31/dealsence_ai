import React, { useEffect, useRef, useState } from 'react';

export function AnimatedNumber({ value, format = (item) => Math.round(item).toLocaleString() }) {
  const target = Number(value) || 0;
  const [display, setDisplay] = useState(0);
  const previous = useRef(0);

  useEffect(() => {
    const reduceMotion = typeof window.matchMedia === 'function'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion) {
      setDisplay(target);
      previous.current = target;
      return undefined;
    }
    const start = previous.current;
    const started = performance.now();
    const duration = 650;
    let frame;
    const tick = (now) => {
      const progress = Math.min(1, (now - started) / duration);
      const eased = 1 - ((1 - progress) ** 3);
      setDisplay(start + ((target - start) * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
      else previous.current = target;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return <><span className="screen-count">{format(display)}</span><span className="print-count">{format(target)}</span></>;
}

export function MetricCard({ label, value, detail, accent = 'violet', format, icon }) {
  return (
    <article className={`premium-metric premium-metric--${accent}`}>
      <div className="premium-metric__top">
        <span>{label}</span>
        {icon && <span className="premium-metric__icon" aria-hidden="true">{icon}</span>}
      </div>
      <strong>{value == null || !Number.isFinite(Number(value)) ? "Unavailable" : <AnimatedNumber value={value} format={format} />}</strong>
      {detail && <small>{detail}</small>}
    </article>
  );
}

export function PageIntro({ eyebrow, title, description, actions }) {
  return (
    <header className="premium-page-intro">
      <div>
        {eyebrow && <span className="premium-eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="premium-page-actions">{actions}</div>}
    </header>
  );
}

export function InsightCard({ title, subtitle, children, className = '' }) {
  return (
    <section className={`premium-panel ${className}`}>
      {(title || subtitle) && (
        <header className="premium-panel__header">
          {title && <h2>{title}</h2>}
          {subtitle && <p>{subtitle}</p>}
        </header>
      )}
      {children}
    </section>
  );
}
