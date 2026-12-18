import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { prefersReducedMotion } from '../hooks/useGsapAnimations';

interface AnimatedNumberProps {
  value: number | null | undefined;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  duration?: number;
  fallback?: string;
}

/**
 * Minimal GSAP-powered tabular number counter that rolls smoothly when KPI
 * telemetry updates arrive.
 */
export const AnimatedNumber: React.FC<AnimatedNumberProps> = ({
  value,
  decimals = 0,
  prefix = '',
  suffix = '',
  duration = 0.72,
  fallback = '—',
}) => {
  const numVal = value !== null && value !== undefined && Number.isFinite(Number(value)) ? Number(value) : null;
  const [display, setDisplay] = useState<number | null>(numVal);
  const currentRef = useRef<number>(numVal ?? 0);

  useEffect(() => {
    if (numVal === null) {
      setDisplay(null);
      return;
    }
    if (prefersReducedMotion()) {
      currentRef.current = numVal;
      setDisplay(numVal);
      return;
    }

    const proxy = { val: currentRef.current };
    const tween = gsap.to(proxy, {
      val: numVal,
      duration,
      ease: 'power2.out',
      onUpdate: () => {
        currentRef.current = proxy.val;
        setDisplay(proxy.val);
      },
      onComplete: () => {
        currentRef.current = numVal;
        setDisplay(numVal);
      },
    });

    return () => {
      tween.kill();
    };
  }, [numVal, duration]);

  if (display === null) return <>{fallback}</>;

  const formatted =
    decimals > 0
      ? display.toFixed(decimals)
      : Math.round(display).toLocaleString('en-IN');

  return (
    <>
      {prefix}
      {formatted}
      {suffix}
    </>
  );
};
