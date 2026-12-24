/** Makes the shapes inside it melt into each other wherever they come close, like drops of water.
 * It blurs the shapes, then sharpens the edge again. Use a lower `sharpness` when the drawing is small. */
import { type ReactNode, useId } from "react";

type Props = { children: ReactNode; sharpness?: number };

export function Melt({ children, sharpness = 10 }: Props) {
  const id = useId();
  const alpha = `0 0 0 ${sharpness} ${0.5 - sharpness * 0.48}`;

  return (
    <>
      <filter
        id={id}
        x="-20%"
        y="-20%"
        width="140%"
        height="140%"
        colorInterpolationFilters="sRGB"
      >
        <feGaussianBlur stdDeviation="4.5" />
        <feColorMatrix values={`1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  ${alpha}`} />
      </filter>
      <g filter={`url(#${id})`}>{children}</g>
    </>
  );
}
