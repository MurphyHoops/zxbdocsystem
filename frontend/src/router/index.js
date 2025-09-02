import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/enterprise/login',
    name: 'EnterpriseLogin',
    component: () => import('../views/EnterpriseLogin.vue'),
    meta: {
      title: '企业登录',
      requiresAuth: false
    }
  },
  // 其他路由配置...
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  // 设置页面标题
  document.title = to.meta.title || '文档管理系统'
  
  // 检查是否需要登录
  if (to.meta.requiresAuth) {
    // TODO: 检查用户是否已登录
    const isAuthenticated = false // 这里需要根据实际情况判断
    if (!isAuthenticated) {
      next('/enterprise/login')
      return
    }
  }
  
  next()
})

export default router 