from script.text import BusinessError


def get_choice_receipt(journal, show_id, operation_id):
    receipt = journal.load_operation(show_id, operation_id)
    if receipt is None:
        raise BusinessError(404, 'choice_not_found', 'choice operation does not exist')
    return receipt


def get_original_delivery(journal, show_id, operation_id):
    return get_choice_receipt(journal, show_id, operation_id)['delivery']
