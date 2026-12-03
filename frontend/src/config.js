const getEnv = (key) => {
  if (window.ENV && Object.prototype.hasOwnProperty.call(window.ENV, key)) {
    const value = window.ENV[key]
    const isPlaceholder = typeof value === 'string' && value.startsWith('${') && value.endsWith('}')
    if (!isPlaceholder && value !== '') {
      if (value === 'true') return true
      if (value === 'false') return false
      return value
    }
  }
  return import.meta.env[key]
}

const baseUrl = import.meta.env.BASE_URL || '/'

export const config = {
  baseUrl,
  formsApiBase: `${baseUrl}api/forms`,
  statusApiBase: `${baseUrl}api/status`,
  cdkApiUrl: (getEnv('VITE_CDK_API_URL') || 'https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0').replace(/\/+$/, ''),
  cdkClientUrl: (getEnv('VITE_CDK_CLIENT_URL') || 'https://ceskadigitalniknihovna.cz').replace(/\/+$/, ''),
  supportEmail: getEnv('VITE_SUPPORT_EMAIL') || 'info@ceskadigitalniknihovna.cz',
  adminRoles: String(getEnv('VITE_ADMIN_ROLES') || 'kramerius_admin,k4_admins').split(',').map((role) => role.trim()).filter(Boolean),
  gaMeasurementId: getEnv('VITE_GA_MEASUREMENT_ID'),
}

export default config
