import { useI18n } from '@/i18n'

export function useAdminError() {
  const { t } = useI18n()
  return (error) => {
    if (error?.status === 401) return t('admin.error.login')
    if (error?.status === 403) return t('admin.error.role')
    if (error?.status === 503) return t('admin.error.unavailable')
    if (error?.status === 404) return t('admin.error.notFound')
    return t('admin.error.generic', { status: error?.status || '?' })
  }
}
