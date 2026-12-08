// HDFS event types. Templates are from Loghub's HDFS_templates.csv; the kind and the
// plain-language meaning are our own reading of each template, not part of Loghub.
export const KINDS = {
  failure: 'Failure',
  warning: 'Warning',
  common: 'Common error',
  normal: 'Normal',
}

const event = (kind, meaning, template) => ({ kind, meaning, template })

export const HDFS_EVENTS = {
  E1: event('warning', 'A DataNode was asked to add a block it already holds.', '<*>Adding an already existing block<*>'),
  E2: event('normal', 'The periodic integrity check of the block passed.', '<*>Verification succeeded for<*>'),
  E3: event('normal', 'A DataNode sent the block to a reader.', '<*>Served block<*>to<*>'),
  E4: event('common', 'Sending the block to a reader raised an exception. Healthy blocks log this often.', '<*>Got exception while serving<*>to<*>'),
  E5: event('normal', 'A DataNode started receiving the block.', '<*>Receiving block<*>src:<*>dest:<*>'),
  E6: event('normal', 'A DataNode finished receiving the block from a source.', '<*>Received block<*>src:<*>dest:<*>of size<*>'),
  E7: event('failure', 'Writing the block failed with an exception.', '<*>writeBlock<*>received exception<*>'),
  E8: event('failure', 'The thread that acknowledges written packets was interrupted.', '<*>PacketResponder<*>for block<*>Interrupted<*>'),
  E9: event('normal', 'The block arrived, with its size and sender.', '<*>Received block<*>of size<*>from<*>'),
  E10: event('failure', 'The thread that acknowledges written packets hit an exception.', '<*>PacketResponder<*>Exception<*>'),
  E11: event('normal', 'The packet acknowledgement thread finished.', '<*>PacketResponder <*> for block <*> terminating<*>'),
  E12: event('failure', 'Forwarding the block to the next DataNode in the pipeline failed.', '<*>:Exception writing block<*>to mirror<*>'),
  E13: event('warning', 'A DataNode received an empty packet for the block.', '<*>Receiving empty packet for block<*>'),
  E14: event('failure', 'An exception occurred while receiving the block.', '<*>Exception in receiveBlock for block<*>'),
  E15: event('warning', 'The write position in the block file was moved, as happens during recovery.', '<*>Changing block file offset of block<*>from<*>to<*>meta file offset to<*>'),
  E16: event('normal', 'The block was copied to another DataNode.', '<*>:Transmitted block<*>to<*>'),
  E17: event('failure', 'Copying the block to another DataNode failed.', '<*>:Failed to transfer<*>to<*>got<*>'),
  E18: event('normal', 'A thread started to copy the block to another DataNode.', '<*>Starting thread to transfer block<*>to<*>'),
  E19: event('warning', 'The block was reopened for writing.', '<*>Reopen Block<*>'),
  E20: event('failure', 'A DataNode tried to delete a block it has no record of.', '<*>Unexpected error trying to delete block<*>BlockInfo not found in volumeMap<*>'),
  E21: event('normal', 'The block file was deleted.', '<*>Deleting block<*>file<*>'),
  E22: event('normal', 'The NameNode allocated a new block.', '<*>BLOCK* NameSystem<*>allocateBlock:<*>'),
  E23: event('normal', 'The NameNode marked a replica for deletion.', '<*>BLOCK* NameSystem<*>delete:<*>is added to invalidSet of<*>'),
  E24: event('warning', 'A block was dropped from the replication queue because no file owns it.', '<*>BLOCK* Removing block<*>from neededReplications as it does not belong to any file<*>'),
  E25: event('normal', 'The NameNode asked a DataNode to copy the block.', '<*>BLOCK* ask<*>to replicate<*>to<*>'),
  E26: event('normal', 'The NameNode recorded a new replica of the block.', '<*>BLOCK* NameSystem<*>addStoredBlock: blockMap updated:<*>is added to<*>size<*>'),
  E27: event('warning', 'The same replica was reported to the NameNode twice.', '<*>BLOCK* NameSystem<*>addStoredBlock: Redundant addStoredBlock request received for<*>on<*>size<*>'),
  E28: event('warning', 'A replica was reported for a block that belongs to no file.', '<*>BLOCK* NameSystem<*>addStoredBlock: addStoredBlock request received for<*>on<*>size<*>But it does not belong to any file.'),
  E29: event('failure', 'A requested block copy did not finish in time.', '<*>PendingReplicationMonitor timed out block<*>'),
  E30: event('normal', 'The NameNode asked a DataNode to delete a block.', '<*>BLOCK* ask <*> to delete <*>'),
}

export const isProblem = (id) => ['failure', 'warning'].includes(HDFS_EVENTS[id]?.kind)
