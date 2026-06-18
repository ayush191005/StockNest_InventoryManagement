/**
 * StockNest — Main JavaScript
 * Handles: hamburger menu, flash auto-dismiss, form validation hints
 */

/* ── Hamburger Menu ── */
const hamburger = document.getElementById('hamburger');
const navLinks  = document.getElementById('navLinks');

if (hamburger && navLinks) {
  hamburger.addEventListener('click', () => {
    navLinks.classList.toggle('open');
    hamburger.classList.toggle('active');
  });

  // Close menu when a link is clicked
  navLinks.querySelectorAll('a').forEach(link => {
    link.addEventListener('click', () => {
      navLinks.classList.remove('open');
      hamburger.classList.remove('active');
    });
  });

  // Close on outside click
  document.addEventListener('click', (e) => {
    if (!hamburger.contains(e.target) && !navLinks.contains(e.target)) {
      navLinks.classList.remove('open');
      hamburger.classList.remove('active');
    }
  });
}

/* ── Hamburger icon animation ── */
const style = document.createElement('style');
style.textContent = `
  .hamburger.active span:nth-child(1) { transform: rotate(45deg) translate(5px, 5px); }
  .hamburger.active span:nth-child(2) { opacity: 0; transform: translateX(-8px); }
  .hamburger.active span:nth-child(3) { transform: rotate(-45deg) translate(5px, -5px); }
`;
document.head.appendChild(style);

/* ── Flash Auto-dismiss (after 5 seconds) ── */
document.querySelectorAll('.flash').forEach(flash => {
  setTimeout(() => {
    flash.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
    flash.style.opacity    = '0';
    flash.style.transform  = 'translateX(20px)';
    setTimeout(() => flash.remove(), 400);
  }, 5000);
});

/* ── Search form: debounce submit on input ── */
const searchInput = document.querySelector('.search-input');
if (searchInput) {
  let debounceTimer;
  searchInput.addEventListener('input', () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      searchInput.closest('form').submit();
    }, 400);
  });
}

/* ── Navbar scroll shadow ── */
const navbar = document.querySelector('.navbar');
if (navbar) {
  window.addEventListener('scroll', () => {
    if (window.scrollY > 8) {
      navbar.style.boxShadow = '0 4px 24px rgba(0,0,0,.08)';
    } else {
      navbar.style.boxShadow = 'none';
    }
  });
}

/* ── Smooth reveal on scroll (feature / about cards) ── */
const revealEls = document.querySelectorAll(
  '.feature-card, .about-card, .service-card, .value-item, .analytics-card'
);
if ('IntersectionObserver' in window && revealEls.length) {
  const io = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.style.animation = 'fadeUp 0.45s ease both';
        io.unobserve(entry.target);
      }
    });
  }, { threshold: 0.1 });
  revealEls.forEach(el => io.observe(el));
}
