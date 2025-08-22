
import { Component, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators, ReactiveFormsModule, FormsModule } from '@angular/forms';
import { CommonModule, DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { SideNavbarComponent } from '../components/side-navbar/side-navbar.component';
import { lastValueFrom } from 'rxjs';

import { Movie, MovieService } from '../../services/movie.service';
import { Screen, Theatre, TheatreService } from '../../services/theatre.service';
import { Show, ShowPayload, ShowService } from '../../services/show.service';
import { AuthService } from '../../services/auth.service';  
import { AdminHeaderComponent } from '../components/admin-header/admin-header.component';

@Component({
  selector: 'app-shows-management',
  templateUrl: './shows-management.component.html', 
  styleUrls: ['./shows-management.component.css'],
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, FormsModule, SideNavbarComponent,AdminHeaderComponent],
  providers: [DatePipe]
})
export class ShowsManagementComponent implements OnInit {
  // Data Properties
  theater: Theatre | null = null;
  movies: Movie[] = [];
  filteredMovies: Movie[] = [];
  allShows: Show[] = [];
  screens: Screen[] = [];

  // UI State
  loading = true;
  error: string | null = null;
  selectedDate: string;
  selectedScreenId: string | null = null;
  searchQuery: string = '';
  isCustomShow: boolean = false;

  todayDate: string;
  tomorrowDate: string;

  showFormVisible = false;
  showViewModal = false;
  isEditing = false;
  currentShow: Show | null = null;
  selectedShow: Show | null = null;

  showTheaterForm = false;
  showDeleteConfirmation = false;
  showToDeleteId: number | null = null;

  // Forms
  showForm: FormGroup;
  theaterForm: FormGroup;

  // Standard showtimes for display
  dailyTimeSlots = ['11:00', '14:00', '18:00', '21:00'];

  constructor(
    private fb: FormBuilder,
    private movieService: MovieService,
    private theatreService: TheatreService,
    private showService: ShowService,
    private authService: AuthService,
    public datePipe: DatePipe
  ) {
    const today = new Date();
    this.todayDate = this.datePipe.transform(today, 'yyyy-MM-dd')!;

    const tomorrow = new Date(today);
    tomorrow.setDate(today.getDate() + 1);
    this.tomorrowDate = this.datePipe.transform(tomorrow, 'yyyy-MM-dd')!;
    
    this.selectedDate = this.todayDate;

    this.showForm = this.fb.group({
      _id: [''],
      movie_id: ['', Validators.required],
      screen_id: ['', Validators.required],
      show_date: [this.todayDate, Validators.required],
      show_time: ['', Validators.required],
      normal_price: [150, [Validators.required, Validators.min(0)]],
      premium_price: [250, [Validators.required, Validators.min(0)]],
      is_active: [true]
    });

    this.theaterForm = this.fb.group({
      name: ['', Validators.required],
      location: ['', Validators.required],
      contact: ['', Validators.required],
      is_active: [true]
    });
  }

  async ngOnInit(): Promise<void> {
    if (!this.authService.isAdmin()) {
      this.error = 'Access Denied: You must be an administrator to view this page.';
      this.loading = false;
      return;
    }
    await this.fetchData();
  }

  async fetchData(): Promise<void> {
    this.loading = true;
    this.error = null;
    try {
      const theatres = await lastValueFrom(this.theatreService.getAllTheatres());
      if (theatres && theatres.length > 0) {
        this.theater = theatres[0];
        this.screens = (await lastValueFrom(this.theatreService.getScreensByTheatre(this.theater._id))) ?? [];
        if (!this.selectedScreenId && this.screens.length > 0) {
            this.selectedScreenId = this.screens[0]._id;
        }
      } else {
        this.error = 'No theatre found. Please add theatre details first.';
        this.loading = false;
        return;
      }
      this.movies = (await lastValueFrom(this.movieService.getAllMovies())) ?? [];
      this.filteredMovies = [...this.movies];
      this.allShows = (await lastValueFrom(this.showService.getAllShows())) ?? [];
      this.loading = false;
    } catch (err: any) {
      this.error = 'Failed to load data. Please try again later.';
      this.loading = false;
      console.error('Error fetching initial data:', err);
      this.handleApiError(err, 'fetch initial data');
    }
  }

  onSearch(): void {
    if (!this.searchQuery) {
      this.filteredMovies = [...this.movies];
      return;
    }
    const query = this.searchQuery.toLowerCase();
    this.filteredMovies = this.movies.filter(movie => 
      movie.title.toLowerCase().includes(query)
    );
  }

  getFilteredScreens(): Screen[] {
    if (this.selectedScreenId) {
      return this.screens.filter(screen => screen._id === this.selectedScreenId);
    }
    return this.screens;
  }

  getCustomShows(): Show[] {
    const standardTimes = this.dailyTimeSlots;
    return this.allShows.filter(show => {
      const showDate = this.datePipe.transform(show.show_datetime, 'yyyy-MM-dd');
      const showTime = this.datePipe.transform(show.show_datetime, 'HH:mm');
      return showDate === this.selectedDate && !standardTimes.includes(showTime!);
    });
  }

  getShowsForScreenAndDate(screenId: string, date: string): Show[] {
    return this.allShows.filter(show => {
      const showDate = this.datePipe.transform(show.show_datetime, 'yyyy-MM-dd');
      return show.screen_id === screenId && showDate === date;
    });
  }


  getAvailableTimeSlots(): string[] {
  if (!this.selectedDate) return [];
  
  const now = new Date();
  const today = this.datePipe.transform(now, 'yyyy-MM-dd');
  
  // If selected date is today, filter out past times
  if (this.selectedDate === today) {
    const currentHour = now.getHours();
    const currentMinute = now.getMinutes();
    
    return this.dailyTimeSlots.filter(slot => {
      const [hours, minutes] = slot.split(':').map(Number);
      return hours > currentHour || 
             (hours === currentHour && minutes > currentMinute);
    });
  }
  
  // For future dates, all slots are available
  return [...this.dailyTimeSlots];
}

  getShowInSlot(screenId: string, date: string, timeSlot: string): Show | undefined {
    const showsOnDate = this.getShowsForScreenAndDate(screenId, date);
    return showsOnDate.find(show => {
      const showTime = this.datePipe.transform(show.show_datetime, 'HH:mm');
      return showTime === timeSlot;
    });
  }

  
   getCustomShowsForScreen(screenId: string): Show[] {
    const standardTimes = this.dailyTimeSlots;
    return this.allShows.filter(show => {
      const showDate = this.datePipe.transform(show.show_datetime, 'yyyy-MM-dd');
      const showTime = this.datePipe.transform(show.show_datetime, 'HH:mm');
      return show.screen_id === screenId && 
             showDate === this.selectedDate && 
             !standardTimes.includes(showTime!);
    });
  }

  isPastShowtime(date: string, timeSlot: string): boolean {
    const now = new Date();
    const showDateTime = new Date(`${date}T${timeSlot}:00`);
    return showDateTime < now;
  }

  openAddCustomShowForm(): void {
    this.isEditing = false;
    this.isCustomShow = true;
    this.currentShow = null;
    this.showForm.reset({
      show_date: this.selectedDate,
      normal_price: 150,
      premium_price: 250,
      is_active: true
    });
    this.showFormVisible = true;
  }

  openAddShowForm(screen: Screen, timeSlot: string): void {
    if (this.isPastShowtime(this.selectedDate, timeSlot)) return;

    this.isEditing = false;
    this.isCustomShow = false;
    this.currentShow = null;
    this.showForm.reset({
      screen_id: screen._id,
      show_date: this.selectedDate,
      show_time: timeSlot,
      normal_price: 150,
      premium_price: 250,
      is_active: true
    });
    this.showFormVisible = true;
  }

  openEditShowForm(show: Show): void {
    this.isEditing = true;
    this.isCustomShow = !this.dailyTimeSlots.includes(this.datePipe.transform(show.show_datetime, 'HH:mm')!);
    this.currentShow = show;
    this.showForm.reset();
    this.showForm.patchValue({
      _id: show._id,
      movie_id: show.movie_id,
      screen_id: show.screen_id,
      show_date: this.datePipe.transform(show.show_datetime, 'yyyy-MM-dd'),
      show_time: this.datePipe.transform(show.show_datetime, 'HH:mm'),
      normal_price: show.normal_price,
      premium_price: show.premium_price,
      is_active: show.is_active
    });
    this.showFormVisible = true;
  }

  openViewShowModal(show: Show): void {
    this.selectedShow = show;
    this.showViewModal = true;
  }

  closeViewShowModal(): void {
    this.showViewModal = false;
    this.selectedShow = null;
  }

  closeShowForm(): void {
    this.showFormVisible = false;
    this.showForm.reset();
    this.currentShow = null;
    this.isCustomShow = false;
  }

  async onSubmitShowForm(): Promise<void> {
    if (this.showForm.invalid) {
      this.showForm.markAllAsTouched();
      return;
    }

    this.loading = true;
    this.error = null;

    const formData = this.showForm.value;
    const showDateTime = new Date(`${formData.show_date}T${formData.show_time}:00`).toISOString();
    
    const showPayload: ShowPayload = {
      movie_id: formData.movie_id,
      screen_id: formData.screen_id,
      show_datetime: showDateTime,
      normal_price: formData.normal_price,
      premium_price: formData.premium_price,
      is_active: formData.is_active
    };

    if (this.isEditing && this.currentShow) {
      try {
        const updatedShow = await lastValueFrom(this.showService.updateShow(this.currentShow._id, showPayload));
        this.allShows = this.allShows.map(s => s._id === updatedShow._id ? updatedShow : s);
        this.closeShowForm();
        this.loading = false;
      } catch (err) {
        this.handleApiError(err, 'update show');
      }
    } else {
      const newShowId = this.allShows.length ? Math.max(...this.allShows.map(s => s._id)) + 1 : 1;
      const payloadWithId = { ...showPayload, _id: newShowId };

      try {
        const addedShow = await lastValueFrom(this.showService.createShow(payloadWithId));
        this.allShows.push(addedShow);
        this.closeShowForm();
        this.loading = false;
      } catch (err) {
        this.handleApiError(err, 'add show');
      }
    }
  }

  confirmDeleteShow(showId: number): void {
    this.showToDeleteId = showId;
    this.showDeleteConfirmation = true;
  }

  async deleteShow(): Promise<void> {
    if (!this.showToDeleteId) {
      this.showDeleteConfirmation = false;
      return;
    }
    this.loading = true;
    this.error = null;
    try {
      await lastValueFrom(this.showService.deleteShow(this.showToDeleteId));
      this.allShows = this.allShows.filter(s => s._id !== this.showToDeleteId);
      this.showDeleteConfirmation = false;
      this.showToDeleteId = null;
      this.loading = false;
    } catch (err) {
      this.handleApiError(err, 'delete show');
    }
  }

  getMovieTitle(movieId: string | undefined): string {
    if (!movieId) return 'Unknown Movie';
    const movie = this.movies.find(m => m._id === movieId);
    return movie ? movie.title : 'Unknown Movie';
  }

  getMoviePoster(movieId: string | undefined): string {
    if (!movieId) return 'assets/default-movie-poster.jpg';
    const movie = this.movies.find(m => m._id === movieId);
    return movie ? movie.poster : 'assets/default-movie-poster.jpg';
  }

  getScreenName(screenId: string | undefined): string {
    if (!screenId) return 'Unknown Screen';
    const screen = this.screens.find(s => s._id === screenId);
    return screen ? screen.name : 'Unknown Screen';
  }

  private handleApiError(error: any, action: string): void {
    console.error(`Error ${action}:`, error);
    if (error.status === 400) {
      this.error = error.error?.msg || 'Invalid data. Please check inputs.';
    } else if (error.status === 401 || error.status === 403) {
      this.error = 'Authentication/Authorization failed. Please login as admin.';
    } else if (error.status === 404) {
      this.error = 'Resource not found. It might have been deleted.';
    } else {
      this.error = `Failed to ${action}. Please try again.`;
    }
    this.loading = false;
    this.showDeleteConfirmation = false;
    this.showFormVisible = false;
    this.showTheaterForm = false;
    this.showViewModal = false;
  }
}