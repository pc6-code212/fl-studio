import {
  ChangeDetectionStrategy,
  Component,
  computed,
  input,
  output
} from '@angular/core';
import { LibraryNode } from '@features/studio/models/studio.model';
import {
  pluginDisplayName,
  pluginFamily
} from '@features/studio/services/plugin';

@Component({
  selector: 'app-plugin-window',
  standalone: true,
  templateUrl: './plugin-window.component.html',
  styleUrl: './plugin-window.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush
})
export class PluginWindowComponent {
  readonly node = input<LibraryNode | null>(null);

  readonly add = output<LibraryNode>();
  readonly preview = output<LibraryNode>();
  readonly close = output<void>();

  readonly knobs = [38, 62, 75, 44, 58, 83];
  readonly pads = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

  readonly name = computed(() => {
    const node = this.node();
    return node ? pluginDisplayName(node) : '';
  });

  readonly family = computed(() => {
    const node = this.node();
    return node ? pluginFamily(node) : 'synth';
  });

  readonly familyLabel = computed(() => {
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
}
