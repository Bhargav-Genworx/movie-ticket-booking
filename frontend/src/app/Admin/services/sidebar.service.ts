// src/app/Admin/services/sidebar.service.ts
import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class SidebarService {
  private _open$ = new BehaviorSubject<boolean>(typeof window !== 'undefined' ? window.innerWidth >= 768 : false);
  open$ = this._open$.asObservable();

  get isOpen(): boolean { return this._open$.value; }

  toggle(): void { this._open$.next(!this._open$.value); }
  open(): void { this._open$.next(true); }
  close(): void { this._open$.next(false); }
}
