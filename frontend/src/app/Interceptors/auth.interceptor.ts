// frontend/src/app/Interceptors/auth.interceptor.ts
import { HttpHandlerFn, HttpEvent, HttpRequest, HttpInterceptorFn } from '@angular/common/http';
import { Observable } from 'rxjs';
import { inject } from '@angular/core'; // Crucial for functional interceptors
import { AuthService } from '../services/auth.service'; // Adjust path if necessary

export const authInterceptor: HttpInterceptorFn = (req: HttpRequest<unknown>, next: HttpHandlerFn): Observable<HttpEvent<unknown>> => {
  const authService = inject(AuthService); // Get AuthService instance

  const token = authService.getToken(); // Get token from localStorage via AuthService
  console.log('AuthInterceptor: Checking token for request to', req.url);
  console.log('AuthInterceptor: Token found:', token ? 'YES (value: ' + token.substring(0, 20) + '...)' : 'NO');

  if (token) {
    // Clone the request and add the Authorization header for FastAPI
    req = req.clone({
      setHeaders: {
        'Authorization': `Bearer ${token}`
      }
    });
  }

  return next(req); // Pass the modified (or original) request to the next handler
};

// // frontend/src/app/Interceptors/auth.interceptor.ts
// import { HttpHandlerFn, HttpEvent, HttpRequest, HttpInterceptorFn, HttpErrorResponse } from '@angular/common/http';
// import { Observable, throwError, from, switchMap, catchError, first } from 'rxjs';
// import { tap } from 'rxjs/operators'; // <-- CORRECTED: Import 'tap'
// import { inject } from '@angular/core';
// import { AuthService } from '../services/auth.service';
// import { Router } from '@angular/router'; // <-- CORRECTED: Import 'Router'

// let isRefreshing = false;
// let refreshSubject: Observable<any> | null = null;

// export const authInterceptor: HttpInterceptorFn = (req: HttpRequest<unknown>, next: HttpHandlerFn): Observable<HttpEvent<unknown>> => {
//   const authService = inject(AuthService);
//   const router = inject(Router);

//   const accessToken = authService.accessToken;

//   const authReq = accessToken ? req.clone({
//     setHeaders: {
//       'x-auth-token': accessToken,
//     },
//     withCredentials: true
//   }) : req.clone({
//     withCredentials: true
//   });

//   return next(authReq).pipe(
//     catchError((error: HttpErrorResponse) => {
//       if (error.status === 401 && !authReq.url.includes('/auth/refresh')) {
//         if (!isRefreshing) {
//           isRefreshing = true;
//           refreshSubject = from(authService.refreshToken()).pipe(
//             catchError((refreshErr) => {
//               isRefreshing = false;
//               authService.logout();
//               return throwError(() => refreshErr);
//             }),
//             tap(() => {
//               isRefreshing = false;
//             })
//           );
//         }

//         return refreshSubject!.pipe(
//           first(),
//           switchMap(() => {
//             const newAccessToken = authService.accessToken;
//             if (newAccessToken) {
//               const newAuthReq = authReq.clone({
//                 setHeaders: {
//                   'x-auth-token': newAccessToken,
//                 }
//               });
//               return next(newAuthReq);
//             }
//             return throwError(() => error);
//           })
//         );
//       }
//       return throwError(() => error);
//     })
//   );
// };