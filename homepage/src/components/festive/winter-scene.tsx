import { PineHorizon } from "./pine-horizon";
import s from "./winter-scene.module.css";

/**
 * Backdrop for the desk: a winter night behind the app chrome. Mounted once in
 * the app layout, fixed between the ground and the content, so it shows through
 * the gutters and around panels without ever sitting under a number.
 */
export function WinterScene() {
  return (
    <div aria-hidden data-winter-item className={s.scene}>
      <div className={`${s.aurora} ${s.auroraA}`} />
      <div className={`${s.aurora} ${s.auroraB}`} />
      <PineHorizon className={s.pines} />
    </div>
  );
}
