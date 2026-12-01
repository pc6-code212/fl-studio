import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import {
  Observable,
  catchError,
  finalize,
  from,
  map,
  of,
  shareReplay,
  switchMap
} from 'rxjs';
import { environment } from '@env/environment';
import { noteToMidi } from '@shared/utils/notes';
import { AudioEngineService } from './audio-engine.service';

/**
 * Streams the plugin's *real* sound from the Flask backend. The server hosts
 * the native plugin and returns a rendered WAV, which is decoded and played
 * through the shared master bus. Renders are cached per plugin + note.
 */
@Injectable({ providedIn: 'root' })
export class PluginRenderService {
  private readonly http = inject(HttpClient);
  private readonly engine = inject(AudioEngineService);
  private readonly baseUrl = environment.apiUrl;

  private readonly cache = new Map<string, AudioBuffer>();
  private readonly pending = new Map<string, Observable<AudioBuffer | null>>();
  private unavailable = false;

  private cacheKey(path: string, note: number, duration: number): string {
    return `${path}|${note}|${duration}`;
  }

  render(
    path: string,
    label: string,
    duration = 1.2
  ): Observable<AudioBuffer | null> {
    const note = noteToMidi(label);
    const key = this.cacheKey(path, note, duration);
    const cached = this.cache.get(key);
    if (cached) {
      return of(cached);
    }
    const existing = this.pending.get(key);
    if (existing) {
      return existing;
    }
    if (this.unavailable) {
      return of(null);
    }
    const request = this.http
      .post(
        `${this.baseUrl}/api/plugins/render`,
        { path, note, duration },
        { responseType: 'arraybuffer' }
      )
      .pipe(
        switchMap(buffer => from(this.engine.decodeAudio(buffer))),
        map(buffer => {
          if (buffer) {
            this.cache.set(key, buffer);
          }
          return buffer;
        }),
        catchError((error: unknown) => {
          if (error instanceof HttpErrorResponse && error.status === 503) {
            this.unavailable = true;
          }
          return of(null);
        }),
        finalize(() => this.pending.delete(key)),
        shareReplay(1)
      );
    this.pending.set(key, request);
    return request;
  }

  /** Play a real plugin note, falling back when the backend host is missing. */
  play(
    path: string,
    label: string,
    volume: number,
    onUnavailable?: () => void,
    duration = 1.2
  ): void {
    const note = noteToMidi(label);
    const key = this.cacheKey(path, note, duration);
    const cached = this.cache.get(key);
    if (cached) {
      this.engine.playBuffer(cached, volume);
      return;
    }
    if (this.unavailable) {
      onUnavailable?.();
      return;
    }
    this.render(path, label, duration).subscribe(buffer => {
      if (buffer) {
        this.engine.playBuffer(buffer, volume);
      } else {
        onUnavailable?.();
      }
    });
  }

  /** Warm the cache for notes the plugin is likely to play. */
  preload(path: string, labels: string[]): void {
    for (const label of labels) {
      this.render(path, label).subscribe();
    }
  }
}
