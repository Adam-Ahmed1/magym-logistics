from flask_babel import LazyString, gettext as _, lazy_gettext as _l

# Error code mapping. The messages use _l (lazy) because this dict is built once,
# when the module loads: each one is translated when it's shown, in the visitor's
# language.
code_to_msg = {
    0: _l("Operation completed successfully."),
    -1: _l("Invalid input provided. Please check the values you entered."),
    -2: _l("This record or value already exists. Please choose another one."),
    -3: _l("You are not authorized to perform this action."),
    -4: _l("This action cannot be performed due to the current status of the record."),
    -5: _l("This business does not deliver to your active address zone."),
    -6: _l("The requested quantity exceeds the allowed limit (maximum 10)."),
    -7: _l("Payment could not be processed. Check your balance or choose another payment method."),
    -8: _l("No riders are currently available in this zone. Please try again shortly."),
    -9: _l("Nothing to process. Please add items before proceeding.")
}


def get_message(code: int, custom_messages: dict = None) -> str:
    # Always returns a plain str: flash() stores messages in the session, which
    # can't hold a lazy string.
    if custom_messages and code in custom_messages:
        message = custom_messages[code]

        if isinstance(message, (str, LazyString)):
            return str(message)

    if code in code_to_msg:
        return str(code_to_msg[code])
    return _("An unexpected error occurred. Please try again.")
