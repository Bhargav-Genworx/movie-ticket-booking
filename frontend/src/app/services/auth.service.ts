// frontend/src/app/core/services/auth.service.ts
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router, ActivatedRoute } from '@angular/router'; // Import ActivatedRoute
import { Observable, BehaviorSubject } from 'rxjs';
import { map, catchError, tap } from 'rxjs/operators';
import { environment } from '../../../environments/environment';

// Define User interface to match backend User model's returned fields
export interface User {
  _id: string; // MongoDB ObjectId
  name?: string;
  email?: string;
  phone: string;
  role: 'admin' | 'user';
  is_verified: boolean;
  dob?: string; // Add dob as it's in your model and profile update
}

@Injectable({
  providedIn: 'root'
})
export class AuthService {
  private apiUrl = environment.apiUrl + '/auth';
  private userSubject: BehaviorSubject<User | null>;
  public user: Observable<User | null>;

  constructor(
    private http: HttpClient, 
    private router: Router,
    private route: ActivatedRoute // Inject ActivatedRoute
  ) {
    const currentUserJson = localStorage.getItem('currentUser');
    this.userSubject = new BehaviorSubject<User | null>(currentUserJson ? JSON.parse(currentUserJson) : null);
    this.user = this.userSubject.asObservable();
  }

  public get currentUserValue(): User | null {
    return this.userSubject.value;
  }

  // POST /api/auth/send-otp
  sendOtp(phone: string): Observable<{ msg: string }> {
    return this.http.post<{ msg: string }>(`${this.apiUrl}/send-otp`, { phone });
  }

  // POST /api/auth/verify-otp
  verifyOtp(phone: string, otp: string): Observable<{ token: string, user: User }> {
    return this.http.post<{ token: string, user: User }>(`${this.apiUrl}/verify-otp`, { phone, otp }).pipe(
      map(response => {
        console.log('Auth Service: OTP verification response:', response);
        if (response && response.token && response.user) {
          console.log('Auth Service: Storing token:', response.token.substring(0, 20) + '...');
          localStorage.setItem('token', response.token);
          localStorage.setItem('currentUser', JSON.stringify(response.user));
          this.userSubject.next(response.user);
          console.log('Auth Service: Token stored. Current token:', this.getToken()?.substring(0, 20) + '...');
          // Don't navigate here - let the component handle navigation
        }
        return response;
      }),
      catchError(err => {
        console.error('OTP verification error:', err);
        throw err;
      })
    );
  }

  // GET /api/auth/me
  getMe(): Observable<User> {
    return this.http.get<User>(`${this.apiUrl}/me`).pipe(
      tap(user => {
        const currentUser = this.currentUserValue;
        if (currentUser && currentUser._id === user._id) {
          localStorage.setItem('currentUser', JSON.stringify(user));
          this.userSubject.next(user);
        }
      }),
      catchError(err => {
        console.error('Error fetching user profile:', err);
        if (err.status === 401 || err.status === 403) {
          this.logout();
        }
        throw err;
      })
    );
  }

  // PUT /api/auth/profile
  updateProfile(profileData: Partial<User>): Observable<User> {
    return this.http.put<User>(`${this.apiUrl}/profile`, profileData).pipe(
      tap(user => {
        localStorage.setItem('currentUser', JSON.stringify(user));
        this.userSubject.next(user);
      }),
      catchError(err => {
        console.error('Error updating profile:', err);
        throw err;
      })
    );
  }

  logout(): void {
    localStorage.removeItem('token');
    localStorage.removeItem('currentUser');
    this.userSubject.next(null);
    this.router.navigate(['/']);
  }

  isAdmin(): boolean {
    const user = this.currentUserValue;
    return user?.role === 'admin';
  }

  getToken(): string | null {
    return localStorage.getItem('token');
  }
  
  isAuthenticated(): boolean {
    return this.getToken() !== null;
  }
}


// // frontend/src/app/services/auth.service.ts
// import { Injectable } from '@angular/core';
// import { HttpClient } from '@angular/common/http';
// import { Router, ActivatedRoute } from '@angular/router';
// import { Observable, BehaviorSubject, throwError } from 'rxjs';
// import { map, catchError, tap } from 'rxjs/operators';
// import { environment } from '../../../environments/environment';

// export interface User {
//   _id: string;
//   name?: string;
//   email?: string;
//   phone: string;
//   role: 'admin' | 'user';
//   is_verified: boolean;
//   dob?: string;
// }

// @Injectable({
//   providedIn: 'root'
// })
// export class AuthService {
//   private apiUrl = environment.apiUrl + '/auth';
//   private userSubject: BehaviorSubject<User | null>;
//   public user: Observable<User | null>;

//   constructor(
//     private http: HttpClient, 
//     private router: Router,
//     private route: ActivatedRoute
//   ) {
//     const currentUserJson = sessionStorage.getItem('currentUser'); // Use sessionStorage
//     this.userSubject = new BehaviorSubject<User | null>(currentUserJson ? JSON.parse(currentUserJson) : null);
//     this.user = this.userSubject.asObservable();
//   }

//   public get currentUserValue(): User | null {
//     return this.userSubject.value;
//   }

//   public get accessToken(): string | null {
//     return sessionStorage.getItem('accessToken');
//   }

//   // New method to store tokens
//   private storeTokens(accessToken: string, user: User): void {
//     sessionStorage.setItem('accessToken', accessToken);
//     sessionStorage.setItem('currentUser', JSON.stringify(user));
//     this.userSubject.next(user);
//   }

//   // POST /api/auth/send-otp
//   sendOtp(phone: string): Observable<{ msg: string; otp?: string }> {
//     return this.http.post<{ msg: string; otp?: string }>(`${this.apiUrl}/send-otp`, { phone });
//   }

//   // POST /api/auth/verify-otp
//   verifyOtp(phone: string, otp: string): Observable<{ token: string, user: User }> {
//     return this.http.post<{ token: string, user: User }>(`${this.apiUrl}/verify-otp`, { phone, otp }).pipe(
//       map(response => {
//         if (response && response.token && response.user) {
//           this.storeTokens(response.token, response.user);

//           const returnUrl = this.route.snapshot.queryParams['returnUrl'] || '/';
//           if (response.user.role === 'admin') {
//             this.router.navigate(['/admin/dashboard']);
//           } else {
//             this.router.navigateByUrl(returnUrl);
//           }
//         }
//         return response;
//       }),
//       catchError(err => {
//         console.error('OTP verification error:', err);
//         return throwError(() => err);
//       })
//     );
//   }

//   // GET /api/auth/refresh
//   refreshToken(): Observable<{ token: string }> {
//     // This endpoint relies on the HttpOnly cookie for the refresh token
//     return this.http.post<{ token: string }>(`${this.apiUrl}/refresh`, {}).pipe(
//       tap(response => {
//         const user = this.currentUserValue;
//         if (response.token && user) {
//           this.storeTokens(response.token, user);
//         }
//       })
//     );
//   }

//   // GET /api/auth/me
//   getMe(): Observable<User> {
//     return this.http.get<User>(`${this.apiUrl}/me`).pipe(
//       tap(user => {
//         const currentUser = this.currentUserValue;
//         if (currentUser && currentUser._id === user._id) {
//           sessionStorage.setItem('currentUser', JSON.stringify(user));
//           this.userSubject.next(user);
//         }
//       }),
//       catchError(err => {
//         console.error('Error fetching user profile:', err);
//         if (err.status === 401 || err.status === 403) {
//           this.logout();
//         }
//         return throwError(() => err);
//       })
//     );
//   }

//   // PUT /api/auth/profile
//   updateProfile(profileData: Partial<User>): Observable<User> {
//     return this.http.put<User>(`${this.apiUrl}/profile`, profileData).pipe(
//       tap(user => {
//         sessionStorage.setItem('currentUser', JSON.stringify(user));
//         this.userSubject.next(user);
//       }),
//       catchError(err => {
//         console.error('Error updating profile:', err);
//         return throwError(() => err);
//       })
//     );
//   }

//   logout(): void {
//     // Call the backend logout endpoint to clear the HttpOnly cookie
//     this.http.get(`${this.apiUrl}/logout`).subscribe({
//       next: () => {
//         this.clearTokens();
//       },
//       error: (err) => {
//         console.error('Logout failed on the backend, but clearing local state.', err);
//         this.clearTokens();
//       }
//     });
//   }

//   // New method to clear tokens from session storage
//   private clearTokens(): void {
//     sessionStorage.removeItem('accessToken');
//     sessionStorage.removeItem('currentUser');
//     this.userSubject.next(null);
//     this.router.navigate(['/']);
//   }

//   isAdmin(): boolean {
//     const user = this.currentUserValue;
//     return user?.role === 'admin';
//   }

//   isAuthenticated(): boolean {
//     return this.accessToken !== null;
//   }
// }