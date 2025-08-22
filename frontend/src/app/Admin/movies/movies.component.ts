import { Component, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { ReactiveFormsModule } from '@angular/forms';
import { SideNavbarComponent } from '../components/side-navbar/side-navbar.component';
import { MovieService, Movie, MoviePayload } from '../../services/movie.service';
import { AdminHeaderComponent } from '../components/admin-header/admin-header.component';
import { FormsModule } from '@angular/forms';

@Component({
  selector: 'app-movies',
  templateUrl: './movies.component.html',
  styleUrls: ['./movies.component.css'],
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, SideNavbarComponent, AdminHeaderComponent, FormsModule],
})
export class MoviesComponent implements OnInit {
  movies: Movie[] = [];
  filteredMovies: Movie[] = [];
  paginatedMovies: Movie[] = [];
  showForm = false;
  showViewModal = false;
  selectedMovie: Movie | null = null;
  isEditing = false;
  currentMovieId: string | null = null;
  loading = true;
  error: string | null = null;
  showDeleteConfirmation = false;
  movieToDelete: string | null = null;
  searchQuery = '';

  // Pagination
  currentPage = 1;
  itemsPerPage = 4;

  // Form options
  ratingOptions = ['U', 'UA', 'A'];
  languageOptions = ['Tamil', 'English', 'Hindi', 'Telugu', 'Malayalam'];
  genreOptions = ['Action', 'Drama', 'Comedy', 'Thriller', 'Romance', 'Historical', 'Sci-Fi', 'Adventure'];
  formatOptions = ['2D', '3D', 'IMAX', '4DX', 'Dolby Atmos'];

  movieForm: FormGroup;

  constructor(
    private fb: FormBuilder,
    private movieService: MovieService,
  ) {
    this.movieForm = this.fb.group({
      id: [''],
      title: ['', Validators.required],
      poster: ['', [Validators.required, Validators.pattern('https?://.+')]],
      rating: ['U', Validators.required],
      language: ['Tamil', Validators.required],
      genres: [[], [Validators.required, Validators.minLength(1)]],
      formats: [[], [Validators.required, Validators.minLength(1)]],
      duration: ['', Validators.required],
      synopsis: ['', Validators.required]
    });
  }

  ngOnInit(): void {
    this.fetchMovies();
  }

  fetchMovies(): void {
    this.loading = true;
    this.error = null;
    this.movieService.getAllMovies().subscribe({
      next: (movies) => {
        this.movies = movies;
        this.filteredMovies = [...movies];
        this.updatePagination();
        this.loading = false;
      },
      error: (err) => {
        this.error = 'Failed to load movies. Please try again later.';
        this.loading = false;
        console.error('Error fetching movies:', err);
      }
    });
  }

  handleImageError(event: any) {
    event.target.src = 'IMAGES/Elio.avif';
  }

  openViewModal(movie: Movie): void {
    this.selectedMovie = movie;
    this.showViewModal = true;
  }

  closeViewModal(): void {
    this.showViewModal = false;
    this.selectedMovie = null;
  }

  openAddForm(): void {
    this.isEditing = false;
    this.currentMovieId = null;
    this.movieForm.reset({
      id: '',
      rating: 'U',
      language: 'Tamil',
      genres: [],
      formats: []
    });
    this.showForm = true;
  }

  openEditForm(movie: Movie): void {
    this.isEditing = true;
    this.currentMovieId = movie._id;
    this.movieForm.patchValue({
      title: movie.title,
      poster: movie.poster,
      rating: movie.rating,
      language: movie.language,
      genres: movie.genre || [],
      formats: movie.formats || [],
      duration: movie.duration,
      synopsis: movie.synopsis
    });
    this.showForm = true;
    this.showViewModal = false;
  }

  closeForm(): void {
    this.showForm = false;
    this.movieForm.reset();
  }

  onSearch(): void {
    if (!this.searchQuery) {
      this.filteredMovies = [...this.movies];
    } else {
      const query = this.searchQuery.toLowerCase();
      this.filteredMovies = this.movies.filter(movie =>
        movie.title.toLowerCase().includes(query) ||
        movie.language.toLowerCase().includes(query)
      );
    }
    this.currentPage = 1;
    this.updatePagination();
  }

  updatePagination(): void {
    const startIndex = (this.currentPage - 1) * this.itemsPerPage;
    const endIndex = startIndex + this.itemsPerPage;
    this.paginatedMovies = this.filteredMovies.slice(startIndex, endIndex);
  }

  // nextPage(): void {
  //   if (this.currentPage * this.itemsPerPage < this.filteredMovies.length) {
  //     this.currentPage++;
  //     this.updatePagination();
  //   }
  // }

  // prevPage(): void {
  //   if (this.currentPage > 1) {
  //     this.currentPage--;
  //     this.updatePagination();
  //   }
  // }

  getEndIndex(): number {
  return Math.min(this.currentPage * this.itemsPerPage, this.filteredMovies.length);
}

  onGenreChange(event: any): void {
    const genre = event.target.value;
    const genres = this.movieForm.get('genres')?.value as string[] || [];

    if (event.target.checked) {
      if (!genres.includes(genre)) {
        genres.push(genre);
      }
    } else {
      const index = genres.indexOf(genre);
      if (index > -1) {
        genres.splice(index, 1);
      }
    }
    this.movieForm.get('genres')?.setValue(genres);
    this.movieForm.get('genres')?.markAsTouched();
  }

  onFormatChange(event: any): void {
    const format = event.target.value;
    const formats = this.movieForm.get('formats')?.value as string[] || [];

    if (event.target.checked) {
      if (!formats.includes(format)) {
        formats.push(format);
      }
    } else {
      const index = formats.indexOf(format);
      if (index > -1) {
        formats.splice(index, 1);
      }
    }
    this.movieForm.get('formats')?.setValue(formats);
    this.movieForm.get('formats')?.markAsTouched();
  }


  

  onSubmit(): void {
    if (this.movieForm.invalid) {
      this.movieForm.markAllAsTouched();
      return;
    }

    this.loading = true;
    const movieData: MoviePayload = this.movieForm.value;

    if (this.isEditing && this.currentMovieId) {
      const updatePayload: Partial<MoviePayload> = { ...movieData };
      delete updatePayload.id;
      this.updateMovie(this.currentMovieId, updatePayload);
    } else {
      this.addMovie(movieData);
    }
  }

  addMovie(movieData: MoviePayload): void {
    this.loading = true;
    let finalMovieData: MoviePayload = { ...movieData };

    if (!finalMovieData.id) {
      const currentMaxIdNum = this.movies.reduce((max, movie) => {
          const num = parseInt(movie._id.replace('M', ''), 10);
          return num > max ? num : max;
      }, 0);
      finalMovieData.id = 'M' + (currentMaxIdNum + 1).toString().padStart(3, '0');
    }

    this.movieService.createMovie(finalMovieData).subscribe({
      next: (newMovie) => {
        this.movies.push(newMovie);
        this.filteredMovies.push(newMovie);
        this.updatePagination();
        this.closeForm();
        this.loading = false;
      },
      error: (err) => {
        this.handleApiError(err, 'add movie');
      }
    });
  }

  updateMovie(id: string, movieData: Partial<MoviePayload>): void {
    this.movieService.updateMovie(id, movieData).subscribe({
      next: (updatedMovie) => {
        this.movies = this.movies.map(movie =>
          movie._id === id ? updatedMovie : movie
        );
        this.filteredMovies = this.filteredMovies.map(movie =>
          movie._id === id ? updatedMovie : movie
        );
        this.updatePagination();
        this.closeForm();
        this.loading = false;
      },
      error: (err) => {
        this.handleApiError(err, 'update movie');
      }
    });
  }

  confirmDelete(id: string): void {
    this.movieToDelete = id;
    this.showDeleteConfirmation = true;
  }

  deleteMovie(): void {
    if (!this.movieToDelete) {
      this.showDeleteConfirmation = false;
      return;
    }

    this.loading = true;
    this.error = null;

    this.movieService.deleteMovie(this.movieToDelete).subscribe({
      next: () => {
        this.movies = this.movies.filter(movie => movie._id !== this.movieToDelete);
        this.filteredMovies = this.filteredMovies.filter(movie => movie._id !== this.movieToDelete);
        this.updatePagination();
        this.showDeleteConfirmation = false;
        this.movieToDelete = null;
        this.loading = false;
      },
      error: (err) => {
        this.handleApiError(err, 'delete movie');
      }
    });
  }

  private handleApiError(error: any, action: string): void {
    console.error(`Error ${action}:`, error);

    if (error.status === 400) {
      this.error = error.error?.msg || 'Invalid data. Please check your inputs.';
    } else if (error.status === 401 || error.status === 403) {
      this.error = 'Authentication/Authorization failed. Please login as admin.';
    } else if (error.status === 404) {
      this.error = 'Resource not found. It might have been deleted.';
    } else {
      this.error = `Failed to ${action}. Please try again.`;
    }

    this.loading = false;
    this.showDeleteConfirmation = false;
  }



  getTotalPages(): number {
  return Math.ceil(this.filteredMovies.length / this.itemsPerPage);
}

getPageNumbers(): number[] {
  const totalPages = this.getTotalPages();
  const current = this.currentPage;
  const delta = 2;
  const range = [];
  
  // Always show first page
  range.push(1);
  
  // Show pages around current page
  for (let i = Math.max(2, current - delta); i <= Math.min(totalPages - 1, current + delta); i++) {
    range.push(i);
  }
  
  // Always show last page if different from first
  if (totalPages > 1) {
    range.push(totalPages);
  }
  
  // Remove duplicates and sort
  return [...new Set(range)].sort((a, b) => a - b);
}

goToPage(page: number): void {
  if (page >= 1 && page <= this.getTotalPages()) {
    this.currentPage = page;
    this.updatePagination();
  }
}

prevPage(): void {
  if (this.currentPage > 1) {
    this.currentPage--;
    this.updatePagination();
  }
}

nextPage(): void {
  if (this.currentPage < this.getTotalPages()) {
    this.currentPage++;
    this.updatePagination();
  }
}
}