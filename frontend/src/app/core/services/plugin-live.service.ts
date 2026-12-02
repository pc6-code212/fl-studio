import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '@env/environment';
import { AudioEngineService } from './audio-engine.service';

export type LiveState = 'idle' | 'starting' | 'connecting' | 'live' | 'error';
export type LiveRole = 'instrument' | 'effect';

export interface LiveStatus {
  state: LiveState;
  message?: string;
}

interface StartResponse {
  id: string;
  ws: string;
  role: LiveRole;
  name: string;
}

/**
 * Opens a native plugin on the backend (dawdreamer) and streams its genuine
 * audio and native editor window to the browser.
 *
 * One voice session at a time. Audio arrives as interleaved PCM16 and is
 * scheduled onto the shared master bus; the UI arrives as JPEG frames.
 */
@Injectable({ providedIn: 'root' })
export class PluginLiveService {
  private readonly http = inject(HttpClient);
  private readonly engine = inject(AudioEngineService);
  private readonly baseUrl = environment.apiUrl;

  readonly status = signal<LiveStatus>({ state: 'idle' });
  readonly role = signal<LiveRole>('instrument');
  readonly name = signal('');

  private socket: WebSocket | null = null;
  private sessionId: string | null = null;
  private token = 0;
  private nextTime = 0;

  private frameHandler: ((blob: Blob) => void) | null = null;
  private sizeHandler: ((width: number, height: number) => void) | null = null;

  onVideo(handler: (blob: Blob) => void): void {
    this.frameHandler = handler;
  }

  onSize(handler: (width: number, height: number) => void): void {
    this.sizeHandler = handler;
  }

  async start(path: string, role: LiveRole): Promise<boolean> {
    this.stop();
    // Unlock the shared AudioContext while we still have the user gesture.
    this.engine.liveContext();
    const token = ++this.token;
    this.role.set(role);
    this.status.set({ state: 'starting' });

    try {
      const response = await firstValueFrom(
        this.http.post<StartResponse>(`${this.baseUrl}/api/plugins/live`, {
          path,
          role
        })
      );
      if (token !== this.token) {
        this.deleteSession(response.id);
        return false;
      }
      this.sessionId = response.id;
      this.name.set(response.name);
      this.status.set({ state: 'connecting' });
      return await this.connect(response.ws, token);
    } catch (error: any) {
      if (token === this.token) {
        const message =
          error?.error?.error ?? error?.message ?? 'Could not open plugin';
        this.status.set({ state: 'error', message });
      }
      return false;
    }
  }

  stop(): void {
    this.token++;
    if (this.socket) {
      try {
        this.socket.close();
      } catch {
        /* ignore */
      }
      this.socket = null;
    }
    if (this.sessionId) {
      this.deleteSession(this.sessionId);
      this.sessionId = null;
    }
    this.nextTime = 0;
    this.status.set({ state: 'idle' });
  }

  noteOn(note: number, velocity = 100, duration = 0.6): void {
    this.send({ type: 'note_on', note, velocity, duration });
  }

  noteOff(note: number): void {
    this.send({ type: 'note_off', note });
  }

  setParam(index: number, value: number): void {
    this.send({ type: 'param', index, value });
  }

  mouse(
    action: 'move' | 'down' | 'up' | 'wheel',
    x: number,
    y: number,
    button = 0,
    delta = 0
  ): void {
    this.send({ type: 'mouse', action, x, y, button, delta });
  }

  private connect(url: string, token: number): Promise<boolean> {
    return new Promise(resolve => {
      const socket = new WebSocket(url);
      socket.binaryType = 'arraybuffer';
      this.socket = socket;
      let settled = false;
      const finish = (value: boolean) => {
        if (!settled) {
          settled = true;
          resolve(value);
        }
      };

      socket.onmessage = event => {
        const data = event.data;
        if (typeof data === 'string') {
          this.handleText(data, token);
          if (this.status().state === 'live') {
            finish(true);
          }
          return;
        }
        this.handleBinary(data as ArrayBuffer, token);
        finish(this.status().state === 'live');
      };

      socket.onerror = () => {
        if (token === this.token && this.status().state !== 'live') {
          this.status.set({
            state: 'error',
            message: 'Live connection failed'
          });
        }
        finish(false);
      };

      socket.onclose = () => {
        if (token === this.token && this.status().state === 'live') {
          this.status.set({
            state: 'error',
            message: 'Live plugin session closed'
          });
        }
        finish(false);
      };

      window.setTimeout(() => finish(this.status().state === 'live'), 15000);
    });
  }

  private handleText(raw: string, token: number): void {
    let message: any;
    try {
      message = JSON.parse(raw);
    } catch {
      return;
    }
    if (token !== this.token) {
      return;
    }
    switch (message.type) {
      case 'hello':
        this.role.set(message.role === 'effect' ? 'effect' : 'instrument');
        if (message.name) {
          this.name.set(message.name);
        }
        this.status.set({ state: 'live' });
        break;
      case 'size':
        this.sizeHandler?.(message.w, message.h);
        break;
      case 'error':
        this.status.set({ state: 'error', message: message.message });
        break;
      default:
        break;
    }
  }

  private handleBinary(buffer: ArrayBuffer, token: number): void {
    if (token !== this.token) {
      return;
    }
    const frame = new Uint8Array(buffer);
    if (frame.length < 2) {
      return;
    }
    const kind = frame[0];
    if (kind === 0x01) {
      this.playPcm(frame.slice(1));
    } else if (kind === 0x02) {
      const blob = new Blob([frame.slice(1)], { type: 'image/jpeg' });
      this.frameHandler?.(blob);
    }
  }

  private playPcm(bytes: Uint8Array): void {
    const sampleBytes = bytes.byteLength - (bytes.byteLength % 4);
    if (sampleBytes <= 0) {
      return;
    }
    const ctx = this.engine.liveContext();
    const output = this.engine.liveOutput();
    const int16 = new Int16Array(bytes.buffer, bytes.byteOffset, sampleBytes / 2);
    const frames = int16.length / 2;
    const buffer = ctx.createBuffer(2, frames, 44100);
    const left = buffer.getChannelData(0);
    const right = buffer.getChannelData(1);
    for (let i = 0; i < frames; i++) {
      left[i] = int16[i * 2] / 32768;
      right[i] = int16[i * 2 + 1] / 32768;
    }
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(output);
    const now = ctx.currentTime;
    // Only jump the playhead forward when the buffer is actually about to be
    // late. Rebuffering while still ahead inserts silence and clips the note
    // (an audible "cut"), so keep a steady cursor and a small safety margin.
    if (this.nextTime < now + 0.01) {
      this.nextTime = now + 0.05;
    }
    source.start(this.nextTime);
    this.nextTime += buffer.duration;
  }

  private send(message: Record<string, unknown>): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  private deleteSession(id: string): void {
    this.http
      .delete(`${this.baseUrl}/api/plugins/live/${id}`)
      .subscribe({ error: () => undefined });
  }
}
