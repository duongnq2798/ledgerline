"use client";

import { useRef, type MouseEvent } from "react";
import s from "./DemoVideo.module.css";

function Play() {
  return (
    <svg className={s.glyph} viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path d="M4.5 2.8v10.4a.6.6 0 0 0 .9.5l8.2-5.2a.6.6 0 0 0 0-1L5.4 2.3a.6.6 0 0 0-.9.5z" fill="currentColor" />
    </svg>
  );
}

function Cross() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true" focusable="false">
      <path d="M4 4l8 8M12 4l-8 8" />
    </svg>
  );
}

/** "Watch demo": a link to the video file that, once the page is interactive, opens it in a modal
 * and starts it. The site serves the file itself and the player is the browser's own; nothing is
 * downloaded before the click (preload="none"), and closing the modal pauses it. A modified click
 * (new tab) and a page without JavaScript follow the link to the file. */
export function DemoVideo({
  src,
  poster,
  captions,
  length,
  made,
  youtube,
  pitch,
  className,
}: {
  src: string;
  poster: string;
  captions: string;
  length: string;
  made: string;
  youtube: string;
  pitch: { url: string; length: string };
  className?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);

  function show(e: MouseEvent<HTMLAnchorElement>) {
    const d = dialog.current;
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || !d || typeof d.showModal !== "function") return;
    e.preventDefault();
    if (video.current) video.current.poster = poster; // a poster in the markup is fetched with the page
    d.showModal();
    // Started by the click itself, so the browser lets it play with sound; if it refuses, the
    // player's own controls are there.
    video.current?.play().catch(() => {});
  }

  function hide() {
    video.current?.pause();
    dialog.current?.close();
  }

  return (
    <>
      <a className={className} href={src} onClick={show}>
        <Play />
        Watch demo
      </a>
      <dialog
        ref={dialog}
        className={s.dialog}
        aria-labelledby="demo-title"
        // Escape closes the dialog natively; every way out stops the video.
        onClose={() => video.current?.pause()}
        // A click on the dim backdrop lands on the dialog itself, outside the panel.
        onClick={(e) => e.target === e.currentTarget && hide()}
      >
        <div className={s.panel}>
          <div className={s.top}>
            <div>
              <h2 id="demo-title" className={s.title}>
                Ledgerline in {length}
              </h2>
              <p className={s.sub}>We change one digit in our own copy of round 135, and the check catches it. Made on {made}.</p>
            </div>
            <button type="button" className={s.close} onClick={hide} aria-label="Close the video">
              <Cross />
            </button>
          </div>
          <video ref={video} className={s.video} src={src} controls playsInline preload="none" width={1920} height={1080}>
            <track kind="captions" src={captions} srcLang="en" label="English" />
            <a href={src}>Download the video</a>
          </video>
          <p className={s.foot}>
            English captions are in the player&rsquo;s menu. AI voice, made with elevenlabs.io. <a href={src}>Open the video file</a>
            {youtube !== "" && (
              <>
                {" · "}
                <a href={youtube}>Watch on YouTube</a>
              </>
            )}
            {" · "}
            <a href={pitch.url}>Longer demo and pitch ({pitch.length})</a>
          </p>
        </div>
      </dialog>
    </>
  );
}
