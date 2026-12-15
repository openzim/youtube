<script setup lang="ts">
import { computed } from 'vue'
import { formatVideoDescription } from '@/utils/description-utils'

const props = defineProps({
  description: {
    type: String,
    required: true
  }
})

const emit = defineEmits<{
  seek: [seconds: number]
}>()

const description = computed(() => formatVideoDescription(props.description))
</script>

<template>
  <v-row>
    <v-col>
      <v-card class="border-thin py-2" rounded="lg" flat>
        <v-card-title class="text-body-large font-weight-medium">Description</v-card-title>
        <v-card-text class="video-description text-pre-wrap" v-if="description.length">
          <template v-for="(item, index) in description" :key="index">
            <button
              v-if="item[1] === 'timestamp'"
              type="button"
              class="video-description-timestamp"
              @click="emit('seek', item[2] ?? 0)"
            >
              {{ item[0] }}
            </button>
            <component
              v-else
              :is="item[1] === 'a' ? 'a' : item[1] === 'br' ? 'br' : 'span'"
              v-bind="
                item[1] === 'a'
                  ? { href: item[0], target: '_blank', rel: 'noopener noreferrer' }
                  : {}
              "
            >
              {{ item[1] === 'br' ? '\n' : item[0] }}
            </component>
          </template>
        </v-card-text>
      </v-card>
    </v-col>
  </v-row>
</template>

<style scoped>
.video-description-timestamp {
  padding: 0;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary));
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}

.video-description-timestamp:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}
</style>
