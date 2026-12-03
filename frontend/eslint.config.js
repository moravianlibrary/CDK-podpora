import js from '@eslint/js'
import vue from 'eslint-plugin-vue'
import globals from 'globals'

export default [
  { ignores: ['dist/', 'public/config.js'] },
  js.configs.recommended,
  ...vue.configs['flat/essential'],
  {
    languageOptions: { globals: globals.browser },
    rules: {
      'vue/component-api-style': ['error', ['script-setup']],
      'vue/block-order': ['error', { order: ['script', 'template', 'style'] }],
      'vue/no-restricted-syntax': ['error',
        { selector: "VElement Identifier[name='$route']", message: 'Use useRoute() in <script setup>.' },
        { selector: "VElement Identifier[name='$router']", message: 'Use useRouter() in <script setup>.' },
      ],
      'no-empty': ['error', { allowEmptyCatch: true }],
      'vue/multi-word-component-names': 'off',
      'vue/no-v-html': 'off',
    },
  },
  { files: ['*.config.js'], languageOptions: { globals: globals.node } },
]
