import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { pinia } from '@/stores/pinia'
import Showcase from '@/views/Showcase.vue'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(_to, _from, savedPosition) {
    // SH-06: restore scroll position on back/forward (e.g. list -> replay -> back).
    if (savedPosition) return savedPosition
    return { top: 0 }
  },
  routes: [
    {
      path: '/',
      name: 'showcase',
      // Showcase is the default public entry point. Keep the other routes
      // lazy, but avoid making the first visit wait for RouterView to discover
      // and fetch its own page chunk after the app has already booted.
      component: Showcase,
      meta: { transition: 'fade-slide', public: true },
    },
    {
      path: '/replay/:publicId',
      name: 'replay',
      component: () => import('@/views/WorkflowReplay.vue'),
      meta: { transition: 'fade-slide', public: true },
    },
    {
      path: '/start',
      name: 'home',
      component: () => import('@/views/Home.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/Login.vue'),
      meta: { transition: 'fade-slide', public: true },
    },
    {
      path: '/dashboard/:threadId?',
      name: 'dashboard',
      component: () => import('@/views/Dashboard.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/review/:threadId?',
      name: 'review',
      component: () => import('@/views/Review.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/brain',
      name: 'brain',
      component: () => import('@/views/BrainView.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/audience',
      name: 'audience',
      component: () => import('@/views/AudienceView.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/analytics',
      name: 'analytics',
      component: () => import('@/views/Analytics.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/evaluation',
      name: 'evaluation',
      component: () => import('@/views/EvaluationView.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/evaluation/:threadId',
      name: 'evaluation-detail',
      component: () => import('@/views/EvaluationView.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/history',
      name: 'history',
      component: () => import('@/views/History.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/help',
      name: 'help',
      component: () => import('@/views/HelpView.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/Settings.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/tui',
      name: 'tui',
      component: () => import('@/views/AgentTUI.vue'),
      meta: { transition: 'fade-slide', requiresAuth: true },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFound.vue'),
      meta: { transition: 'fade-slide', public: true },
    },
  ],
})

// Auth guard — wait for initialization to avoid flash with stale tokens
router.beforeEach(async (to, _from, next) => {
  const authStore = useAuthStore(pinia)

  // Public immersive pages render independently of authentication. Avoid a
  // token validation round-trip delaying their first paint; protected routes
  // and the login redirect still initialize auth before continuing.
  const skipInitialAuthValidation = to.name === 'showcase' || to.name === 'replay'
  if (!skipInitialAuthValidation && !authStore.isInitialized) {
    await authStore.initialize()
  }

  const requiresAuth = to.meta.requiresAuth

  if (requiresAuth && !authStore.isAuthenticated) {
    next({ name: 'login', query: { redirect: to.fullPath } })
  } else if (to.name === 'login' && authStore.isAuthenticated) {
    next({ name: 'dashboard' })
  } else {
    next()
  }
})

export default router
