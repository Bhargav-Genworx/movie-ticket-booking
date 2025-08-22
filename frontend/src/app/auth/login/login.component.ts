import { Component, OnInit, Output, EventEmitter } from '@angular/core';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, ActivatedRoute } from '@angular/router';
import { AuthService, User } from '../../services/auth.service'; // Adjust path if necessary
import { CommonModule } from '@angular/common';

@Component({
  imports: [ReactiveFormsModule, CommonModule],
  selector: 'app-login',
  templateUrl: './login.component.html',
})
export class LoginComponent implements OnInit {
  loginForm: FormGroup;
  isOTPSent = false; // Flag to switch between phone input and OTP input
  phoneForOTP: string = ''; // Stores the phone number after sending OTP
  errorMessage: string = '';
  isLoading = false; // To show loading spinner/state
  @Output() close = new EventEmitter<void>(); // Emits when login modal should close
  private returnUrl: string | null = null; // Where to redirect after successful login

  constructor(
    private fb: FormBuilder,
    private authService: AuthService,
    private router: Router,
    private route: ActivatedRoute
  ) {
    this.loginForm = this.fb.group({
      phone: ['', [Validators.required, Validators.pattern(/^\d{10}$/)]],
      otp: ['', [Validators.required, Validators.pattern(/^\d{6}$/)]] // OTP is 6 digits
    });
  }

  ngOnInit(): void {
    if (this.authService.currentUserValue) {
      this.close.emit(); // Close the login modal if already logged in
    }
    // Read returnUrl from query params if present (AuthGuard sets this)
    this.returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
  }

  goBack(): void {
    this.isOTPSent = false;
    this.loginForm.get('phone')?.enable();
    this.loginForm.get('otp')?.reset();
    this.errorMessage = '';
  }

  onSubmit(): void {
    if (!this.isOTPSent) {
      this.sendOTP();
    } else {
      this.verifyOTP();
    }
  }

  // private sendOTP(): void {
  //   this.errorMessage = '';
  //   if (this.loginForm.controls['phone'].invalid) {
  //     this.errorMessage = 'Please enter a valid 10-digit mobile number.';
  //     this.loginForm.controls['phone'].markAsTouched();
  //     return;
  //   }

  //   this.isLoading = true;
  //   this.phoneForOTP = this.loginForm.value.phone;

  //   this.authService.sendOtp(this.phoneForOTP).subscribe({
  //     next: (res: { msg: string }) => {
  //       console.log(res.msg);
  //       this.isOTPSent = true;
  //       this.loginForm.get('phone')?.disable();
  //       this.isLoading = false;
  //       this.errorMessage = '';
  //     },
  //     error: (err: any) => {
  //       this.isLoading = false;
  //       console.error('Error sending OTP:', err);
  //       this.errorMessage = err.error?.msg || 'Failed to send OTP. Please try again.';
  //     },
  //   });
  // }

  private sendOTP(): void {
  this.errorMessage = '';
  // this.successMessage = ''; // Clear any previous success message
  // this.displayOtpForTesting = ''; // Clear any previous OTP

  if (this.loginForm.controls['phone'].invalid) {
    this.errorMessage = 'Please enter a valid 10-digit mobile number.';
    this.loginForm.controls['phone'].markAsTouched();
    return;
  }

  this.isLoading = true;
  this.phoneForOTP = this.loginForm.value.phone;

  this.authService.sendOtp(this.phoneForOTP).subscribe({
    next: (res: { msg: string; otp?: string }) => { // Update the type to include 'otp'
      console.log(res.msg);
      this.isOTPSent = true;
      this.loginForm.get('phone')?.disable();
      this.isLoading = false;
      this.errorMessage = ''; // Ensure error message is cleared on success

      // Set the success message to be displayed

      // For testing/development: display the OTP received from the backend
      // IMPORTANT: Remove this line and any display of 'displayOtpForTesting' in production
      if (res.otp) {
        console.log(`Received OTP: ${res.otp}`); // Log it for visibility during development
      }
    },
    error: (err: any) => {
      this.isLoading = false;
      console.error('Error sending OTP:', err);
      this.errorMessage = err.error?.msg || 'Failed to send OTP. Please try again.';

    },
  });
}


  private verifyOTP(): void {
    this.errorMessage = '';
    if (this.loginForm.controls['otp'].invalid) {
      this.errorMessage = 'Please enter a valid 6-digit OTP.';
      this.loginForm.controls['otp'].markAsTouched();
      return;
    }

    this.isLoading = true;
    const otp = this.loginForm.value.otp;

    this.authService.verifyOtp(this.phoneForOTP, otp).subscribe({
      next: (response: { token: string, user: User }) => {
        console.log('Login successful', response.user);
        this.isLoading = false;
        this.errorMessage = '';

        this.close.emit();

        // Navigate based on user role
        if (response.user.role === 'admin') {
          this.router.navigate(['/admin/dashboard']);
        } else {
          // If we have a returnUrl (and it's a safe internal route), go there; else go home
          if (this.returnUrl && this.returnUrl.startsWith('/')) {
            this.router.navigateByUrl(this.returnUrl);
          } else {
            this.router.navigate(['/']);
          }
        }
      },
      error: (err: any) => {
        this.isLoading = false;
        console.error('Failed to verify OTP:', err);
        this.errorMessage = err.error?.msg || 'Invalid or expired OTP. Please try again.';
      }
    });
  }

  closeLoginModal(): void {
    this.close.emit();
    document.body.classList.remove('no-scroll');
  }

  resetFormState(): void {
    this.loginForm.reset();
    this.loginForm.get('phone')?.enable();
    this.isOTPSent = false;
    this.phoneForOTP = '';
    this.errorMessage = '';
    this.isLoading = false;
  }
}


// // frontend/src/app/auth/login/login.component.ts
// import { Component, OnInit, Output, EventEmitter } from '@angular/core';
// import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
// import { Router } from '@angular/router';
// import { AuthService, User } from '../../services/auth.service';
// import { CommonModule } from '@angular/common';

// @Component({
//   imports: [ReactiveFormsModule, CommonModule],
//   selector: 'app-login',
//   templateUrl: './login.component.html',
// })
// export class LoginComponent implements OnInit {
//   loginForm: FormGroup;
//   isOTPSent = false;
//   phoneForOTP: string = '';
//   errorMessage: string = '';
//   isLoading = false;
//   @Output() close = new EventEmitter<void>();

//   constructor(
//     private fb: FormBuilder,
//     private authService: AuthService,
//     private router: Router
//   ) {
//     this.loginForm = this.fb.group({
//       phone: ['', [Validators.required, Validators.pattern(/^\d{10}$/)]],
//       otp: ['', [Validators.required, Validators.pattern(/^\d{6}$/)]]
//     });
//   }

//   ngOnInit(): void {
//     if (this.authService.isAuthenticated()) {
//       this.close.emit();
//     }
//   }

//   goBack(): void {
//     this.isOTPSent = false;
//     this.loginForm.get('phone')?.enable();
//     this.loginForm.get('otp')?.reset();
//     this.errorMessage = '';
//   }

//   onSubmit(): void {
//     if (!this.isOTPSent) {
//       this.sendOTP();
//     } else {
//       this.verifyOTP();
//     }
//   }

//   private sendOTP(): void {
//     this.errorMessage = '';
//     if (this.loginForm.controls['phone'].invalid) {
//       this.errorMessage = 'Please enter a valid 10-digit mobile number.';
//       this.loginForm.controls['phone'].markAsTouched();
//       return;
//     }

//     this.isLoading = true;
//     this.phoneForOTP = this.loginForm.value.phone;

//     this.authService.sendOtp(this.phoneForOTP).subscribe({
//       next: (res: { msg: string; otp?: string }) => {
//         console.log(res.msg);
//         this.isOTPSent = true;
//         this.loginForm.get('phone')?.disable();
//         this.isLoading = false;
//         this.errorMessage = '';

//         if (res.otp) {
//           console.log(`Received OTP: ${res.otp}`);
//         }
//       },
//       error: (err: any) => {
//         this.isLoading = false;
//         console.error('Error sending OTP:', err);
//         this.errorMessage = err.error?.msg || 'Failed to send OTP. Please try again.';
//       },
//     });
//   }

//   private verifyOTP(): void {
//     this.errorMessage = '';
//     if (this.loginForm.controls['otp'].invalid) {
//       this.errorMessage = 'Please enter a valid 6-digit OTP.';
//       this.loginForm.controls['otp'].markAsTouched();
//       return;
//     }

//     this.isLoading = true;
//     const otp = this.loginForm.value.otp;

//     this.authService.verifyOtp(this.phoneForOTP, otp).subscribe({
//       next: (response: { token: string, user: User }) => {
//         this.isLoading = false;
//         this.errorMessage = '';
//         this.closeLoginModal();
//       },
//       error: (err: any) => {
//         this.isLoading = false;
//         console.error('Failed to verify OTP:', err);
//         this.errorMessage = err.error?.msg || 'Invalid or expired OTP. Please try again.';
//       }
//     });
//   }

//   closeLoginModal(): void {
//     this.close.emit();
//     document.body.classList.remove('no-scroll');
//   }

//   resetFormState(): void {
//     this.loginForm.reset();
//     this.loginForm.get('phone')?.enable();
//     this.isOTPSent = false;
//     this.phoneForOTP = '';
//     this.errorMessage = '';
//     this.isLoading = false;
//   }
// }