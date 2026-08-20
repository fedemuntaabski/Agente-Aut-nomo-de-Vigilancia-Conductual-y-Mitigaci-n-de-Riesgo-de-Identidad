import { get, postWithKey } from './client'
import { ReentrenamientoLogEntryInSchema, ReentrenamientoLogListOutSchema } from '../types/schemas'
import type { ReentrenamientoLogEntryIn, ReentrenamientoLogListOut } from '../types'

export function getReentrenamientoLog(): Promise<ReentrenamientoLogListOut> {
  return get('/config/reentrenamiento-log', ReentrenamientoLogListOutSchema)
}

export function postReentrenamientoLog(entry: ReentrenamientoLogEntryIn): Promise<ReentrenamientoLogEntryIn> {
  return postWithKey('/config/reentrenamiento-log', ReentrenamientoLogEntryInSchema, entry)
}
