"""Dynamic blocks and output fields must follow exactly the unresolved features."""
import json
import copy
import unittest
from unittest.mock import patch

from feature_extraction.keywords.engine import extract_product, load_config
from feature_extraction.shared.settings import BASE
from feature_extraction.llm import prompt_builder
from feature_extraction.llm.prompt_builder import SCHEMAS, build_prompt, requested_features, choices, is_multi_value
from feature_extraction.llm.validation import merge_result, validate_response


KEYWORDS, _ = load_config(BASE / 'keywords/definitions', SCHEMAS)


class PromptTests(unittest.TestCase):
    def category_case(self, category, assigned=None):
        section = next(section for section, name in SCHEMAS if name == category)
        source = dict(product_id='target', name='Product', description='', brand='Brand',
                      section=section, category=category, gender='Women', composition='100% cotton',
                      original_category='SHORT SKIRTS' if category == 'Skirts' else 'SHORT DRESSES')
        record = extract_product(source, KEYWORDS[(section, category)], SCHEMAS[(section, category)])
        record['features'].update(assigned or {})
        missing = requested_features(record)
        features = {}
        for feature, rule in missing.items():
            allowed = choices(category, feature, rule)
            value = 'Other' if 'Other' in allowed else allowed[0]
            features[feature] = [value] if is_multi_value(rule) else value
        prompt = build_prompt(record, source, [])
        response = {'product_status': 'ok', 'product_reason': '', 'features': features}
        if 'outside_schema_reasons' in prompt['generation_config']['responseSchema']['properties']:
            response['outside_schema_reasons'] = {}
        return record, prompt, response

    def test_all_supported_categories_have_complete_llm_definitions_and_valid_outputs(self):
        for category in prompt_builder.DEFINITIONS:
            with self.subTest(category=category):
                record, prompt, response = self.category_case(category)
                requested = set(requested_features(record))
                schema = prompt['generation_config']['responseSchema']['properties']['features']['properties']
                self.assertEqual(set(schema), requested)
                self.assertEqual(set(prompt_builder.category_definitions(category)), requested)
                for feature, spec in prompt_builder.category_definitions(category).items():
                    block = '\n'.join([spec['definition'], spec['instruction'], 'Allowed values:'])
                    self.assertIn(block, prompt['parts'][0]['text'])
                merged = validate_response(response, record)
                self.assertEqual(set(merged), set(SCHEMAS[(record['section'], category)]))
                for key, value in record['features'].items():
                    self.assertEqual(merged[key], value)
                self.assertFalse(any('REFERENCE' in p.get('text', '') for p in prompt['parts']))
                if category in ('Dresses', 'Skirts'):
                    self.assertNotIn('length', schema)

    def test_shared_definitions_cover_even_fields_not_sent_to_the_llm(self):
        for (_, category), schema in SCHEMAS.items():
            shared = {**prompt_builder.COMMON_DEFINITIONS, **prompt_builder.DEFINITIONS[category]}
            self.assertEqual(set(shared), set(schema))
            for feature, spec in shared.items():
                with self.subTest(category=category, feature=feature):
                    self.assertTrue(spec['definition'])
                    self.assertEqual(set(spec['values']), set(schema[feature]['values']))
            record, _, _ = self.category_case(category)
            del record['features']['gender']
            with self.assertRaisesRegex(ValueError, 'Unsupported LLM features'):
                requested_features(record)

    def test_feature_headers_and_exclusive_labels_match_schema(self):
        for category in prompt_builder.DEFINITIONS:
            record, prompt, _ = self.category_case(category)
            text = prompt['parts'][0]['text']
            fields = prompt['generation_config']['responseSchema']['properties']['features']['properties']
            for feature, rule in requested_features(record).items():
                with self.subTest(category=category, feature=feature):
                    block = text.split(f'\n{feature} (')[1].split('\n\n')[0]
                    header = block.splitlines()[0]
                    schema = fields[feature]
                    variants = schema.get('anyOf', [schema])
                    fallback = any('outside_schema' in item.get('enum', []) for item in variants)
                    self.assertEqual('outside_schema allowed' in header, fallback)
                    if is_multi_value(rule):
                        maximum = max(item.get('maxItems', 0) for item in variants)
                        self.assertIn(f'multi-choice, 1–{maximum} values', header)
                        exclusive = rule.get('exclusive_values', [])
                        self.assertEqual('Exclusive labels:' in block, bool(exclusive))
                        if exclusive:
                            self.assertIn('Exclusive labels: ' + ', '.join(exclusive) + '.', block)
                    else:
                        self.assertIn('single-choice', header)

    def test_shared_features_have_consistent_definitions(self):
        definitions = {category: prompt_builder.category_definitions(category)
                       for category in prompt_builder.DEFINITIONS}
        for category in ['Polos', 'Bodysuits']:
            for feature in ['colors', 'pattern', 'sleeve_length']:
                self.assertEqual(definitions[category][feature], definitions['T-shirts'][feature])
        self.assertEqual(definitions['Polos']['fit'], definitions['T-shirts']['fit'])
        self.assertEqual(definitions['Bodysuits']['neckline'], definitions['T-shirts']['neckline'])
        for feature in ['strap_style', 'strap_width']:
            self.assertEqual(definitions['Bodysuits'][feature], definitions['Dresses'][feature])
        self.assertEqual(definitions['Skirts']['colors'], definitions['T-shirts']['colors'])
        self.assertEqual(definitions['Skirts']['pattern']['values'], definitions['T-shirts']['pattern']['values'])

    def test_matching_features_keep_the_same_wording_across_categories(self):
        definitions = prompt_builder.DEFINITIONS
        for category in ['Cargo Pants', 'Sweatpants & Lounge Pants', 'Jeans']:
            for feature in ['fit', 'leg_shape', 'length', 'rise', 'waistband_type', 'cuff_style']:
                self.assertEqual(definitions[category][feature], definitions['Trousers'][feature])
        for feature in ['fit', 'rise', 'waistband_type']:
            self.assertEqual(definitions['Shorts'][feature], definitions['Trousers'][feature])
        self.assertEqual(definitions['Trousers']['rise']['values'], definitions['Skirts']['rise']['values'])
        for category in ['Shirts', 'Blouses']:
            for feature in ['sleeve_length', 'fit']:
                self.assertEqual(definitions[category][feature], definitions['T-shirts'][feature])
        self.assertEqual(definitions['Shirts']['length'], definitions['Blouses']['length'])
        self.assertEqual(definitions['Blouses']['neckline'], definitions['Dresses']['neckline'])
        for feature in ['hood', 'closure_type', 'insulation']:
            for category in ['Trench Coats', 'Jackets', 'Bombers', 'Vests']:
                self.assertEqual(definitions[category][feature], definitions['Classic Coats'][feature])
        for category in ['Trench Coats', 'Jackets']:
            self.assertEqual(definitions[category]['collar_type'], definitions['Classic Coats']['collar_type'])
        self.assertEqual(definitions['Trench Coats']['length'], definitions['Classic Coats']['length'])
        for category in ['Bombers', 'Vests']:
            self.assertEqual(definitions[category]['length'], definitions['Jackets']['length'])

    def test_composition_is_sent_only_when_insulation_is_requested(self):
        def payloads(category):
            _, prompt, _ = self.category_case(category)
            return [json.loads(part['text'].split('\n', 1)[1]) for part in prompt['parts']
                    if part.get('text', '').startswith('TARGET PRODUCT\n')]
        self.assertEqual([payload['composition'] for payload in payloads('Jackets')], ['100% cotton'])
        self.assertTrue(all('composition' not in payload for payload in payloads('Trousers')))

    def test_common_pattern_is_used_by_every_category(self):
        common = copy.deepcopy(prompt_builder.COMMON_DEFINITIONS)
        common['pattern']['instruction'] = 'Shared pattern instruction.'
        with patch.object(prompt_builder, 'COMMON_DEFINITIONS', common):
            for category in prompt_builder.DEFINITIONS:
                with self.subTest(category=category):
                    _, prompt, _ = self.category_case(category)
                    self.assertIn('Shared pattern instruction.', prompt['parts'][0]['text'])
                    self.assertNotIn('pattern', prompt_builder.DEFINITIONS[category])
                    self.assertNotIn('colors', prompt_builder.DEFINITIONS[category])

    def test_category_definition_overrides_the_common_feature(self):
        common = copy.deepcopy(prompt_builder.COMMON_DEFINITIONS)
        common['pattern']['instruction'] = 'Shared pattern instruction.'
        categories = copy.deepcopy(prompt_builder.DEFINITIONS)
        categories['T-shirts']['pattern'] = copy.deepcopy(common['pattern'])
        categories['T-shirts']['pattern']['instruction'] = 'Category pattern instruction.'
        with patch.object(prompt_builder, 'COMMON_DEFINITIONS', common), \
             patch.object(prompt_builder, 'DEFINITIONS', categories):
            _, tshirt, _ = self.category_case('T-shirts')
            _, dress, _ = self.category_case('Dresses')
            self.assertIn('Category pattern instruction.', tshirt['parts'][0]['text'])
            self.assertNotIn('Shared pattern instruction.', tshirt['parts'][0]['text'])
            self.assertIn('Shared pattern instruction.', dress['parts'][0]['text'])

    def test_skirt_type_accepts_multiple_values_and_other_alone(self):
        record, prompt, response = self.category_case('Skirts')
        schema = prompt['generation_config']['responseSchema']['properties']['features']['properties']
        ordinary, exclusive = schema['skirt_type']['anyOf']
        self.assertEqual(ordinary['maxItems'], 5)
        self.assertEqual(set(ordinary['items']['enum']), {'Pleated', 'Wrap', 'Asymmetric', 'Tiered', 'Ruffled'})
        self.assertEqual(exclusive, {'type': 'ARRAY', 'items': {'type': 'STRING', 'enum': ['Other']},
                                     'minItems': 1, 'maxItems': 1})
        for value in [['Pleated', 'Asymmetric'], ['Wrap', 'Tiered', 'Ruffled'], ['Other']]:
            with self.subTest(value=value):
                response['features']['skirt_type'] = value
                self.assertEqual(validate_response(response, record)['skirt_type'], value)
        for value in ['Pleated', [], ['Pleated', 'Pleated'], ['Other', 'Wrap'], ['outside_schema'], 'outside_schema']:
            with self.subTest(invalid=value):
                response['features']['skirt_type'] = value
                with self.assertRaises(ValueError):
                    validate_response(response, record)

    def test_skirt_rise_can_report_outside_schema_with_reason(self):
        record, _, response = self.category_case('Skirts')
        response['features']['rise'] = 'outside_schema'
        with self.assertRaises(ValueError):
            validate_response(response, record)
        response['outside_schema_reasons'] = {'rise': 'The waistband is hidden in every view.'}
        self.assertEqual(validate_response(response, record)['rise'], 'outside_schema')

        final = merge_result(record, response, {'call_id': 'test'})
        self.assertEqual(final['status'], 'needs_review')
        self.assertNotIn('rise', final['features'])
        self.assertEqual(final['outside_schema_reasons'], response['outside_schema_reasons'])

    def test_rejection_preserves_rule_features_and_metadata(self):
        record, _, _ = self.category_case('Skirts')
        original = copy.deepcopy(record)
        self.assertTrue(original['features'])
        self.assertTrue(original['feature_metadata'])
        for status in ('out_of_category', 'unusable_product'):
            response = dict(product_status=status, product_reason='Wrong garment',
                            features=None, outside_schema_reasons={})
            final = merge_result(record, response, {'call_id': 'test'})
            self.assertEqual(final['status'], 'rejected_by_llm')
            self.assertEqual(final['product_status'], status)
            self.assertEqual(final['product_reason'], response['product_reason'])
            self.assertEqual(final['features'], original['features'])
            self.assertEqual(final['feature_metadata'], original['feature_metadata'])
            self.assertEqual(record, original)

    def test_bodysuit_strap_dependency_includes_standard_sleeved(self):
        record, prompt, response = self.category_case('Bodysuits')
        self.assertIn('strap_style is Strapless or Standard Sleeved.', prompt['parts'][0]['text'])
        for style in ['Strapless', 'Standard Sleeved']:
            response['features'].update(strap_style=style, strap_width='Not Applicable')
            self.assertEqual(validate_response(response, record)['strap_width'], 'Not Applicable')
            response['features']['strap_width'] = 'Wide'
            with self.assertRaises(ValueError):
                validate_response(response, record)

    def test_assigned_strap_style_limits_target_width_options(self):
        cases = (
            ('Dresses', 'Off-Shoulder', {'Spaghetti', 'Wide', 'Other'}),
            ('Bodysuits', 'Standard Sleeved', {'Not Applicable'}),
            ('Tank tops & Camisoles', 'Strapless', {'Not Applicable'}),
        )
        for category, style, expected in cases:
            with self.subTest(category=category, style=style):
                _, prompt, _ = self.category_case(category, {'strap_style': style})
                fields = prompt['generation_config']['responseSchema']['properties']['features']['properties']
                self.assertEqual(set(fields['strap_width']['enum']), expected)
                self.assertNotIn('strap_style', fields)
                definitions = prompt['parts'][0]['text']
                self.assertNotIn('\nstrap_style (', definitions)
                width_block = definitions.split('\nstrap_width (single-choice)\n')[1].split('\n\n')[0]
                labels = {line[2:].split(':', 1)[0] for line in width_block.splitlines()
                          if line.startswith('- ')}
                self.assertEqual(labels, expected)

    def neckline_prompt(self, category):
        section = 'Dresses' if category == 'Dresses' else 'Tops'
        source = dict(product_id='target', name='Black product', description='', brand='Brand',
                      section=section, category=category, gender='Women', composition='100% cotton',
                      original_category='SHORT DRESSES')
        record = extract_product(source, KEYWORDS[(section, category)], SCHEMAS[(section, category)])
        return build_prompt(record, source, [])

    def test_editing_tshirt_definition_does_not_change_other_categories(self):
        before = {category: self.neckline_prompt(category) for category in
                  ['T-shirts', 'Dresses', 'Tank tops & Camisoles']}
        definitions = copy.deepcopy(prompt_builder.DEFINITIONS)
        definitions['T-shirts']['neckline']['instruction'] = 'T-shirt neckline instruction.'
        definitions['T-shirts']['neckline']['values']['Crewneck'] = 'T-shirt crewneck description.'
        with patch.object(prompt_builder, 'DEFINITIONS', definitions):
            tshirt = self.neckline_prompt('T-shirts')
            self.assertIn('T-shirt neckline instruction.', tshirt['parts'][0]['text'])
            self.assertIn('T-shirt crewneck description.', tshirt['parts'][0]['text'])
            self.assertNotEqual(tshirt, before['T-shirts'])
            for category in ['Dresses', 'Tank tops & Camisoles']:
                self.assertEqual(self.neckline_prompt(category), before[category])

    def test_missing_category_definition_has_no_shared_fallback(self):
        definitions = copy.deepcopy(prompt_builder.DEFINITIONS)
        del definitions['Dresses']
        with patch.object(prompt_builder, 'DEFINITIONS', definitions):
            with self.assertRaisesRegex(ValueError, 'No LLM feature definitions for category: Dresses'):
                self.neckline_prompt('Dresses')

    def test_category_values_are_used_by_prompt_and_response_schema(self):
        for category, collared in [('T-shirts', False), ('Dresses', True)]:
            prompt = self.neckline_prompt(category)
            text = prompt['parts'][0]['text']
            schema = prompt['generation_config']['responseSchema']['properties']['features']['properties']
            self.assertEqual('Collared' in schema['neckline']['enum'], collared)
            self.assertEqual('- Collared:' in text, collared)

    def test_assigned_features_are_omitted_in_all_three_categories(self):
        for section, category in [('Tops', 'T-shirts'), ('Dresses', 'Dresses'), ('Tops', 'Tank tops & Camisoles')]:
            with self.subTest(category=category):
                source = dict(product_id='target', name='Black product', description='', brand='Brand',
                              section=section, category=category, gender='Women', composition='100% cotton',
                              original_category='SHORT DRESSES')
                record = extract_product(source, KEYWORDS[(section, category)], SCHEMAS[(section, category)])
                # All supported categories expose these fields; sleeve length is locked where applicable.
                if 'sleeve_length' in SCHEMAS[(section, category)]:
                    record['features']['sleeve_length'] = 'Short Sleeve'
                missing = requested_features(record)
                prompt = build_prompt(record, source, [])
                fields = prompt['generation_config']['responseSchema']['properties']['features']['properties']
                self.assertEqual(set(fields), set(missing))
                self.assertFalse(any('REFERENCE' in p.get('text', '') for p in prompt['parts']))
                definitions = prompt['parts'][0]['text']
                self.assertNotIn('\nsleeve_length (', definitions)
                if category == 'Dresses':
                    self.assertNotIn('length', fields)

    def test_unrequested_outside_schema_reasons_must_be_empty(self):
        record, _, response = self.category_case('Skirts')
        features = validate_response(response, record)
        pattern = features.pop('pattern')
        record['features'] = features
        response = {'product_status': 'ok', 'product_reason': '', 'features': {'pattern': pattern}}
        expected = validate_response(response, record)
        self.assertEqual(validate_response({**response, 'outside_schema_reasons': {}}, record), expected)
        for reasons in ({'pattern': 'Unexpected reason'}, None, []):
            with self.subTest(reasons=reasons):
                with self.assertRaisesRegex(ValueError, 'Unexpected response keys'):
                    validate_response({**response, 'outside_schema_reasons': reasons}, record)

    def test_repeated_keyword_values_are_ignored(self):
        record, _, response = self.category_case('T-shirts')
        expected = validate_response(response, record)
        for value in (None, 'Women', 'Men'):
            with self.subTest(value=value):
                response['features']['gender'] = value
                raw = copy.deepcopy(response)
                self.assertEqual(validate_response(response, record), expected)
                self.assertEqual(response, raw)

    def test_unknown_feature_is_rejected_even_if_null(self):
        record, _, response = self.category_case('T-shirts')
        response['features']['unknown'] = None
        with self.assertRaises(ValueError):
            validate_response(response, record)

    def test_repeated_keyword_preserves_value_and_metadata(self):
        record, _, response = self.category_case('T-shirts')
        expected = merge_result(record, response, {'call_id': 'test'})
        response['features']['gender'] = 'Men'
        actual = merge_result(record, response, {'call_id': 'test'})
        self.assertEqual(actual, expected)
        self.assertEqual(actual['features']['gender'], 'Women')
        self.assertEqual(actual['feature_metadata']['gender'], record['feature_metadata']['gender'])

    def test_repeated_keyword_does_not_replace_missing_features(self):
        source = dict(product_id='1', name='Black tee', description='', brand='Brand', section='Tops',
                      category='T-shirts', gender='Men', composition='100% cotton')
        record = extract_product(source, KEYWORDS[('Tops', 'T-shirts')], SCHEMAS[('Tops', 'T-shirts')])
        with self.assertRaises(ValueError):
            validate_response({'product_status': 'ok', 'product_reason': '',
                               'features': {'gender': 'Women'}, 'outside_schema_reasons': {}}, record)


if __name__ == '__main__':
    unittest.main()
