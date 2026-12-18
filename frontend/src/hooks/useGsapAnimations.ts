import { useEffect, useLayoutEffect, type RefObject } from 'react';
import gsap from 'gsap';

export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

const POP_SELECTOR = [
  '.gsap-pop',
  '.aqua-pop-card',
  '.grid > .bg-white',
  '.space-y-6 > .bg-white',
  '.space-y-5 > .bg-white',
].join(', ');

function collectPopTargets(root: HTMLElement): HTMLElement[] {
  const seen = new Set<HTMLElement>();
  const raw = Array.from(root.querySelectorAll<HTMLElement>(POP_SELECTOR));
  const out: HTMLElement[] = [];

  for (const el of raw) {
    if (seen.has(el)) continue;
    if (el.dataset.gsapSkip === '1' || el.closest('[data-gsap-skip="1"]')) continue;
    if (el.classList.contains('leaflet-container') || el.closest('.leaflet-container')) continue;
    seen.add(el);
    out.push(el);
  }
  return out;
}

/**
 * Orchestrates minimalist GSAP page transitions and automatic staggered pop
 * reveals for hero metrics, grids, and cards inside <main>, including newly
 * mounted TanStack Query results via a lightweight MutationObserver.
 */
export function useGsapPageChoreography(
  containerRef: RefObject<HTMLElement | null>,
  pageKey: string
): void {
  useLayoutEffect(() => {
    const root = containerRef.current;
    if (!root || prefersReducedMotion()) return;

    const animateNodes = (nodes: HTMLElement[], baseDelay = 0) => {
      const fresh = nodes.filter((el) => el.dataset.gsapSeen !== pageKey);
      if (fresh.length === 0) return;

      fresh.forEach((el) => {
        el.dataset.gsapSeen = pageKey;
      });

      gsap.fromTo(
        fresh,
        { y: 14, scale: 0.978, opacity: 0 },
        {
          y: 0,
          scale: 1,
          opacity: 1,
          duration: 0.44,
          delay: baseDelay,
          stagger: { amount: Math.min(0.28, fresh.length * 0.04), from: 'start' },
          ease: 'back.out(1.25)',
          clearProps: 'transform,opacity',
          overwrite: 'auto',
        }
      );
    };

    const ctx = gsap.context(() => {
      // Pop page headline cleanly
      const headings = Array.from(root.querySelectorAll<HTMLElement>('h1, .gsap-hero'));
      if (headings.length > 0) {
        gsap.fromTo(
          headings.slice(0, 3),
          { y: 10, opacity: 0 },
          {
            y: 0,
            opacity: 1,
            duration: 0.34,
            stagger: 0.05,
            ease: 'power2.out',
            clearProps: 'transform,opacity',
          }
        );
      }

      animateNodes(collectPopTargets(root), 0.03);
    }, root);

    let pendingFrame: number | null = null;
    const observer = new MutationObserver(() => {
      if (pendingFrame !== null) return;
      pendingFrame = window.requestAnimationFrame(() => {
        pendingFrame = null;
        if (!containerRef.current) return;
        const fresh = collectPopTargets(containerRef.current);
        animateNodes(fresh, 0);
      });
    });

    observer.observe(root, { childList: true, subtree: true });

    // Subtle pointer press & hover micro-pop on explicit .gsap-interactive elements
    const handlePointerEnter = (ev: Event) => {
      const target = (ev.target as HTMLElement | null)?.closest<HTMLElement>('.gsap-hover-pop');
      if (!target) return;
      gsap.to(target, { y: -3, scale: 1.01, duration: 0.22, ease: 'power2.out', overwrite: 'auto' });
    };
    const handlePointerLeave = (ev: Event) => {
      const target = (ev.target as HTMLElement | null)?.closest<HTMLElement>('.gsap-hover-pop');
      if (!target) return;
      gsap.to(target, { y: 0, scale: 1, duration: 0.24, ease: 'power2.out', overwrite: 'auto' });
    };

    root.addEventListener('pointerover', handlePointerEnter);
    root.addEventListener('pointerout', handlePointerLeave);

    return () => {
      observer.disconnect();
      if (pendingFrame !== null) window.cancelAnimationFrame(pendingFrame);
      root.removeEventListener('pointerover', handlePointerEnter);
      root.removeEventListener('pointerout', handlePointerLeave);
      ctx.revert();
    };
  }, [containerRef, pageKey]);
}

/**
 * Elastic GSAP entrance for emergency modals and credential dialogs.
 */
export function useGsapModalPop(
  isOpen: boolean,
  backdropRef: RefObject<HTMLElement | null>,
  cardRef: RefObject<HTMLElement | null>
): void {
  useEffect(() => {
    if (!isOpen || prefersReducedMotion()) return;
    const backdrop = backdropRef.current;
    const card = cardRef.current;
    if (!backdrop && !card) return;

    const ctx = gsap.context(() => {
      if (backdrop) {
        gsap.fromTo(
          backdrop,
          { opacity: 0 },
          { opacity: 1, duration: 0.24, ease: 'power2.out', clearProps: 'opacity' }
        );
      }
      if (card) {
        gsap.fromTo(
          card,
          { scale: 0.88, y: 20, opacity: 0 },
          {
            scale: 1,
            y: 0,
            opacity: 1,
            duration: 0.42,
            ease: 'back.out(1.65)',
            clearProps: 'transform,opacity',
          }
        );
      }
    });

    return () => ctx.revert();
  }, [isOpen, backdropRef, cardRef]);
}

/**
 * Slide-pop GSAP reveal for live notifications/banners.
 */
export function useGsapToastPop(
  isOpen: boolean,
  toastRef: RefObject<HTMLElement | null>,
  keyDep?: string | number
): void {
  useEffect(() => {
    const el = toastRef.current;
    if (!isOpen || !el || prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        { x: 36, scale: 0.92, opacity: 0 },
        {
          x: 0,
          scale: 1,
          opacity: 1,
          duration: 0.42,
          ease: 'back.out(1.55)',
          clearProps: 'transform,opacity',
        }
      );
    }, el);

    return () => ctx.revert();
  }, [isOpen, toastRef, keyDep]);
}
