import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  ViewChild,
  computed,
  effect,
  inject,
  input,
  output,
  signal
} from '@angular/core';
import { AudioEngineService } from '@core/services/audio-engine.service';
import { PluginLiveService } from '@core/services/plugin-live.service';
import { PluginRenderService } from '@core/services/plugin-render.service';
import { LibraryNode } from '@features/studio/models/studio.model';
import {
  firstPluginFile,
  pluginCategory,
  pluginDisplayName,
  pluginFamily
} from '@features/studio/services/plugin';
import { noteToMidi } from '@shared/utils/notes';

const KEY_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

@Component({
  selector: 'app-plugin-window',
  standalone: true,
  templateUrl: './plugin-window.component.html',
  styleUrl: './plugin-window.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush
})
export class PluginWindowComponent {
  private readonly live = inject(PluginLiveService);
  private readonly pluginAudio = inject(PluginRenderService);
  private readonly engine = inject(AudioEngineService);

  @ViewChild('liveCanvas') canvasRef?: ElementRef<HTMLCanvasElement>;

  readonly node = input<LibraryNode | null>(null);
  /** When set, auto-audition the plugin once it is live (rack channel press). */
  readonly autoAudition = input<number | null>(null);

  readonly add = output<LibraryNode>();
  readonly preview = output<LibraryNode>();
  readonly close = output<void>();

  readonly knobs = [38, 62, 75, 44, 58, 83];
  readonly pads = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

  readonly noteKeys = KEY_NAMES.map((label, index) => ({
    label,
    black: label.includes('#'),
    midi: noteToMidi('C4') + index
  }));

  readonly hasVideo = signal(false);
  readonly nativeSize = signal<{ w: number; h: number }>({ w: 0, h: 0 });
  readonly liveStatus = this.live.status;
  readonly liveRole = this.live.role;

  readonly isLive = computed(() => this.live.status().state === 'live');
  readonly isConnecting = computed(() => {
    const state = this.live.status().state;
    return state === 'starting' || state === 'connecting';
  });
  readonly liveError = computed(() => {
    const status = this.live.status();
    return status.state === 'error'
      ? status.message ?? 'Live plugin unavailable'
      : '';
  });

  private lastMove = 0;
  private auditioned = false;

  readonly name = computed(() => {
    const node = this.node();
    return node ? pluginDisplayName(node) : '';
  });

  readonly family = computed(() => {
    const node = this.node();
    return node ? pluginFamily(node) : 'synth';
  });

  readonly category = computed(() => {
    const node = this.node();
    return node ? pluginCategory(node) : 'instrument';
  });

  readonly isEffect = computed(() => this.category() === 'effect');

  readonly familyLabel = computed(() => {
    if (this.isEffect()) {
      return 'Mixer effect';
    }
    switch (this.family()) {
      case 'guitar':
        return 'Guitar instrument';
      case 'sax':
        return 'Sax / brass instrument';
      default:
        return 'Virtual instrument';
    }
  });

  readonly path = computed(() => this.node()?.path ?? '');

  constructor() {
    this.live.onVideo(blob => this.drawFrame(blob));
    this.live.onSize((w, h) => this.nativeSize.set({ w, h }));

    effect(
      onCleanup => {
        const node = this.node();
        const file = node ? firstPluginFile(node) : undefined;
        this.auditioned = false;
        if (!file) {
          return;
        }
        const role = this.category();
        this.hasVideo.set(false);
        this.live.start(file.path, role);
        onCleanup(() => this.live.stop());
      },
      { allowSignalWrites: true }
    );

    // Once the native host is live, play the channel's real sound.
    effect(() => {
      const status = this.live.status();
      const volume = this.autoAudition();
      const node = this.node();
      if (!node || volume == null || this.isEffect() || this.auditioned) {
        return;
      }
      if (status.state !== 'live') {
        return;
      }
      this.auditioned = true;
      window.setTimeout(
        () => this.live.noteOn(noteToMidi('C5'), 110, 1.4),
        150
      );
    });

    // If the native host cannot load (e.g. a 32-bit plugin), fall back to the
    // backend-rendered / synth voice so the channel still makes sound.
    effect(() => {
      const status = this.live.status();
      const volume = this.autoAudition();
      const node = this.node();
      if (!node || volume == null || this.isEffect() || this.auditioned) {
        return;
      }
      if (status.state !== 'error') {
        return;
      }
      this.auditioned = true;
      const path = firstPluginFile(node)?.path ?? node.path;
      this.pluginAudio.play(path, 'C5', volume, () =>
        this.engine.playChannelNote(
          pluginDisplayName(node),
          volume,
          'C5',
          'plugin'
        )
      );
    });
  }

  onAdd(): void {
    const node = this.node();
    if (node) {
      this.add.emit(node);
    }
  }

  onPreview(): void {
    const node = this.node();
    if (node) {
      this.preview.emit(node);
    }
  }

  onKeyDown(midi: number): void {
    if (this.isLive()) {
      this.live.noteOn(midi, 100, 0.8);
    }
  }

  onKeyUp(midi: number): void {
    if (this.isLive()) {
      this.live.noteOff(midi);
    }
  }

  onPointerDown(event: PointerEvent): void {
    const point = this.point(event);
    if (!point) {
      return;
    }
    (event.target as Element).setPointerCapture?.(event.pointerId);
    this.live.mouse('down', point.x, point.y, event.button === 2 ? 2 : 0);
  }

  onPointerUp(event: PointerEvent): void {
    const point = this.point(event);
    if (!point) {
      return;
    }
    this.live.mouse('up', point.x, point.y, event.button === 2 ? 2 : 0);
  }

  onPointerMove(event: PointerEvent): void {
    const point = this.point(event);
    if (!point) {
      return;
    }
    if (event.buttons === 0) {
      const now = performance.now();
      if (now - this.lastMove < 45) {
        return;
      }
      this.lastMove = now;
    }
    this.live.mouse('move', point.x, point.y);
  }

  onWheel(event: WheelEvent): void {
    event.preventDefault();
    const point = this.point(event);
    if (!point) {
      return;
    }
    this.live.mouse('wheel', point.x, point.y, 0, event.deltaY < 0 ? 1 : -1);
  }

  private point(event: MouseEvent): { x: number; y: number } | null {
    const canvas = this.canvasRef?.nativeElement;
    if (!canvas) {
      return null;
    }
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) {
      return null;
    }
    return {
      x: Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)),
      y: Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height))
    };
  }

  private drawFrame(blob: Blob): void {
    createImageBitmap(blob)
      .then(bitmap => {
        const canvas = this.canvasRef?.nativeElement;
        if (!canvas) {
          bitmap.close();
          return;
        }
        if (canvas.width !== bitmap.width) {
          canvas.width = bitmap.width;
        }
        if (canvas.height !== bitmap.height) {
          canvas.height = bitmap.height;
        }
        const context = canvas.getContext('2d');
        if (context) {
          context.drawImage(bitmap, 0, 0);
        }
        bitmap.close();
        if (!this.hasVideo()) {
          this.hasVideo.set(true);
        }
      })
      .catch(() => undefined);
  }
}
